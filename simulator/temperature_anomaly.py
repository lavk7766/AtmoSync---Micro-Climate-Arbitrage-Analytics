"""Stateful, product-aware temperature anomaly monitoring.

The monitor complements (rather than replaces) the stateless product-range
alert evaluator and alert lifecycle manager. It tracks continuous excursions,
adds recovery hysteresis, reports telemetry gaps, and can optionally report
rate-of-change events when a project-specific rate limit is configured.

Default values are engineering/prototype settings, not certified cold-chain
or food-safety limits.
"""

from collections.abc import Mapping
from datetime import datetime, timezone
import math

from simulator.product_reference import ProductReference


class TemperatureAnomalyMonitor:
    """Track temperature excursions independently for each container.

    Args:
        sustained_duration_seconds: Minimum continuous breach duration before
            a sustained anomaly is emitted. A telemetry gap greater than
            ``max_telemetry_gap_seconds`` restarts an unsustained duration.
        recovery_hysteresis_c: Temperature must move this far back inside the
            product reference range before the active temperature alert clears.
        critical_duration_seconds: Continuous breach duration required to
            escalate a sustained warning to critical severity.
        max_telemetry_gap_seconds: A larger gap is recorded as a data-quality
            event. It prevents an unsustained breach from being treated as
            continuous across the gap.
        max_rate_of_change_c_per_second: Optional rate threshold. Disabled by
            default because a validated project-specific baseline is required.
    """

    def __init__(
        self,
        sustained_duration_seconds=60.0,
        recovery_hysteresis_c=0.5,
        critical_duration_seconds=300.0,
        max_telemetry_gap_seconds=10.0,
        max_rate_of_change_c_per_second=None,
    ):
        self._sustained_duration_seconds = self._positive_number(
            sustained_duration_seconds,
            "sustained_duration_seconds",
        )

        self._critical_duration_seconds = self._positive_number(
            critical_duration_seconds,
            "critical_duration_seconds",
        )

        if (
            self._critical_duration_seconds
            < self._sustained_duration_seconds
        ):
            raise ValueError(
                "critical_duration_seconds must be greater than or equal "
                "to sustained_duration_seconds"
            )

        self._recovery_hysteresis_c = self._non_negative_number(
            recovery_hysteresis_c,
            "recovery_hysteresis_c",
        )

        self._max_telemetry_gap_seconds = self._positive_number(
            max_telemetry_gap_seconds,
            "max_telemetry_gap_seconds",
        )

        if max_rate_of_change_c_per_second is None:
            self._max_rate_of_change_c_per_second = None
        else:
            self._max_rate_of_change_c_per_second = self._positive_number(
                max_rate_of_change_c_per_second,
                "max_rate_of_change_c_per_second",
            )

        self._breaches = {}
        self._last_observations = {}
        self._rate_change_active = set()
        self._history = []

    @staticmethod
    def _positive_number(value, name):
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
            or value <= 0
        ):
            raise ValueError(f"{name} must be a finite positive number")

        return float(value)

    @staticmethod
    def _non_negative_number(value, name):
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
            or value < 0
        ):
            raise ValueError(
                f"{name} must be a finite non-negative number"
            )

        return float(value)

    @staticmethod
    def _parse_timestamp(value):
        if isinstance(value, datetime):
            parsed = value
        elif isinstance(value, str):
            try:
                parsed = datetime.fromisoformat(
                    value.strip().replace("Z", "+00:00")
                )
            except ValueError as exc:
                raise ValueError(
                    "Event timestamp must be valid ISO 8601"
                ) from exc
        else:
            raise ValueError(
                "Event timestamp must be a datetime or ISO 8601 string"
            )

        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError("Event timestamp must include a timezone")

        return parsed.astimezone(timezone.utc)

    @staticmethod
    def _validate_temperature(value):
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
        ):
            raise ValueError(
                "temperature_c must be a finite numeric value"
            )

        return float(value)

    @staticmethod
    def _container_id(event):
        value = event.get("container_id")

        if not isinstance(value, str) or not value.strip():
            raise ValueError(
                "Event must contain a valid container_id"
            )

        return value.strip().upper()

    @staticmethod
    def _iso(value):
        return value.isoformat().replace("+00:00", "Z")

    def _actual_condition(self, temperature, product_reference):
        if temperature > product_reference.recommended_temp_max_c:
            return "ABOVE_MAXIMUM"

        if temperature < product_reference.recommended_temp_min_c:
            return "BELOW_MINIMUM"

        return None

    def _is_recovered(self, state, temperature):
        if state["condition"] == "ABOVE_MAXIMUM":
            return temperature <= (
                state["recommended_max"]
                - self._recovery_hysteresis_c
            )

        return temperature >= (
            state["recommended_min"]
            + self._recovery_hysteresis_c
        )

    def _start_breach(
        self,
        container_id,
        timestamp,
        temperature,
        condition,
        product_reference,
    ):
        self._breaches[container_id] = {
            "container_id": container_id,
            "condition": condition,
            "first_seen_at": timestamp,
            "last_seen_at": timestamp,
            "latest_value": temperature,
            "observation_count": 1,
            "sustained_emitted": False,
            "critical_emitted": False,
            "continuity_reset_count": 0,
            "recommended_min": product_reference.recommended_temp_min_c,
            "recommended_max": product_reference.recommended_temp_max_c,
            "product_name": product_reference.product_name,
            "product_stage_or_variety": (
                product_reference.product_stage_or_variety
            ),
        }
    def restore_active_breaches(
        self,
        episodes,
        product_references,
        restored_at,
    ):
        """Restore unresolved temperature breaches after a restart.

        The sustained-duration timer starts again at restored_at.
        Existing sustained and critical notification states are preserved.
        """
        if not isinstance(episodes, (list, tuple)):
            raise TypeError("episodes must be a list or tuple")

        if not isinstance(product_references, Mapping):
            raise TypeError("product_references must be a mapping")

        timestamp = self._parse_timestamp(restored_at)
        restored = 0

        for record in episodes:
            if not isinstance(record, Mapping):
                raise TypeError("Each episode must be a mapping")

            if record.get("parameter") != "temperature_c":
                continue
            if record.get("alert_type") not in {
                "TEMP_HIGH",
                "TEMP_LOW",
            }:
                continue

            if record.get("status") in {
                "RECOVERED",
                "RESOLVED",
                "OBSERVED",
            }:
                continue

            container_id = self._container_id(record)
            product_reference = product_references.get(container_id)

            if product_reference is None:
                raise ValueError(
                    f"Missing product reference for {container_id}"
                )

            condition = record.get("condition")

            if condition not in {"ABOVE_MAXIMUM", "BELOW_MINIMUM"}:
                raise ValueError(
                    f"Invalid restored temperature condition: {condition}"
                )

            severity = str(record.get("severity", "")).upper()

            if severity not in {"WARNING", "CRITICAL"}:
                raise ValueError(
                    f"Invalid restored temperature severity: {severity}"
                )

            status = record.get("status")
            interrupted = status == "INTERRUPTED"

            sustained_emitted = (
                not interrupted
                and (
                    status in {"SUSTAINED", "ESCALATED", "ACKNOWLEDGED"}
                    or severity == "CRITICAL"
                )
            )
            critical_emitted = (
                not interrupted and severity == "CRITICAL"
            )

            recommended_min = (
                record.get("recommended_min")
                if record.get("recommended_min") is not None
                else product_reference.recommended_temp_min_c
            )
            recommended_max = (
                record.get("recommended_max")
                if record.get("recommended_max") is not None
                else product_reference.recommended_temp_max_c
            )

            if recommended_min > recommended_max:
                raise ValueError(
                    "Restored temperature minimum exceeds maximum"
                )

            if container_id in self._breaches:
                raise ValueError(
                    f"Temperature breach already exists for {container_id}"
                )

            self._breaches[container_id] = {
                "container_id": container_id,
                "condition": condition,
                "first_seen_at": timestamp,
                "last_seen_at": timestamp,
                "latest_value": record.get("observed_value"),
                "observation_count": 0,
                "sustained_emitted": sustained_emitted,
                "critical_emitted": critical_emitted,
                "continuity_reset_count": 0,
                "recommended_min": recommended_min,
                "recommended_max": recommended_max,
                "product_name": product_reference.product_name,
                "product_stage_or_variety": (
                    product_reference.product_stage_or_variety
                ),
            }

            # The first post-restart event establishes a new observation
            # baseline. Do not treat the downtime as a telemetry gap.
            self._last_observations.pop(container_id, None)

            restored += 1

        return restored
    def _emit(self, record, events):
        snapshot = dict(record)
        events.append(snapshot)
        self._history.append(dict(snapshot))

    def process_event(self, event, product_reference):
        """Process one valid telemetry event and return newly detected events.

        The returned list contains only meaningful transitions/findings:
        sustained breach, critical escalation, recovery of a sustained breach,
        telemetry gap, or optional rate-of-change event.

        The initial threshold warning remains the responsibility of
        ``evaluate_sensor_alerts`` plus ``AlertLifecycleManager``.
        """
        if not isinstance(event, Mapping):
            raise TypeError("Event must be a mapping")

        if not isinstance(product_reference, ProductReference):
            raise TypeError(
                "product_reference must be a ProductReference"
            )

        container_id = self._container_id(event)
        timestamp = self._parse_timestamp(event.get("timestamp"))
        temperature = self._validate_temperature(
            event.get("temperature_c")
        )

        previous = self._last_observations.get(container_id)

        if previous is not None and timestamp <= previous["timestamp"]:
            raise ValueError(
                "Temperature event timestamps must increase strictly "
                "per container"
            )

        events = []
        gap_seconds = None

        if previous is not None:
            gap_seconds = (
                timestamp - previous["timestamp"]
            ).total_seconds()

            if gap_seconds > self._max_telemetry_gap_seconds:
                self._emit(
                    {
                        "anomaly_type": "TEMP_DATA_QUALITY",
                        "condition": "TELEMETRY_GAP",
                        "status": "OBSERVED",
                        "container_id": container_id,
                        "timestamp": self._iso(timestamp),
                        "gap_seconds": gap_seconds,
                        "maximum_expected_gap_seconds": (
                            self._max_telemetry_gap_seconds
                        ),
                    },
                    events,
                )

                # A telemetry gap ends the previous rate-change
                # observation streak.
                self._rate_change_active.discard(container_id)

        if (
            previous is not None
            and self._max_rate_of_change_c_per_second is not None
            and 0 < gap_seconds <= self._max_telemetry_gap_seconds
        ):
            rate = (
                abs(
                    temperature - previous["temperature_c"]
                )
                / gap_seconds
            )

            rate_key = container_id

            if rate > self._max_rate_of_change_c_per_second:
                if rate_key not in self._rate_change_active:
                    self._rate_change_active.add(rate_key)

                    self._emit(
                        {
                            "anomaly_type": "TEMP_RATE_OF_CHANGE",
                            "condition": "RATE_ABOVE_CONFIGURED_LIMIT",
                            "status": "NEW",
                            "container_id": container_id,
                            "timestamp": self._iso(timestamp),
                            "previous_temperature_c": (
                                previous["temperature_c"]
                            ),
                            "temperature_c": temperature,
                            "change_c": (
                                temperature - previous["temperature_c"]
                            ),
                            "elapsed_seconds": gap_seconds,
                            "rate_c_per_second": rate,
                            "configured_limit_c_per_second": (
                                self._max_rate_of_change_c_per_second
                            ),
                        },
                        events,
                    )
            else:
                self._rate_change_active.discard(rate_key)

        condition = self._actual_condition(
            temperature,
            product_reference,
        )

        state = self._breaches.get(container_id)

        if state is not None:
            # Do not carry an active excursion across a product-reference
            # change; the previous reference no longer describes this load.
            reference_changed = (
                state["recommended_min"]
                != product_reference.recommended_temp_min_c
                or state["recommended_max"]
                != product_reference.recommended_temp_max_c
                or state["product_name"]
                != product_reference.product_name
                or state["product_stage_or_variety"]
                != product_reference.product_stage_or_variety
            )

            if reference_changed:
                if state["sustained_emitted"]:
                    self._emit(
                        {
                            "anomaly_type": self._sustained_type(
                                state["condition"]
                            ),
                            "condition": state["condition"],
                            "status": "RECOVERED",
                            "recovery_reason": (
                                "PRODUCT_REFERENCE_CHANGED"
                            ),
                            "container_id": container_id,
                            "recovered_at": self._iso(timestamp),
                            "latest_temperature_c": temperature,
                            "duration_seconds": (
                                timestamp - state["first_seen_at"]
                            ).total_seconds(),
                        },
                        events,
                    )

                self._breaches.pop(container_id, None)
                state = None

        if state is not None:
            # A long gap breaks continuity. If a sustained episode was
            # already announced, mark it interrupted instead of claiming
            # unobserved time was continuously outside the product range.
            gap_reset = (
                gap_seconds is not None
                and gap_seconds > self._max_telemetry_gap_seconds
            )

            if gap_reset:
                if state["sustained_emitted"]:
                    self._emit(
                        {
                            "anomaly_type": self._sustained_type(
                                state["condition"]
                            ),
                            "condition": state["condition"],
                            "status": "INTERRUPTED",
                            "interruption_reason": "TELEMETRY_GAP",
                            "container_id": container_id,
                            "interrupted_at": self._iso(timestamp),
                            "gap_seconds": gap_seconds,
                            "previous_first_seen_at": (
                                self._iso(state["first_seen_at"])
                                if state["first_seen_at"] is not None
                                else None
                            ),
                            "previous_last_seen_at": self._iso(
                                state["last_seen_at"]
                            ),
                        },
                        events,
                    )

                state["sustained_emitted"] = False
                state["critical_emitted"] = False
                state["continuity_reset_count"] += 1

                if condition == state["condition"]:
                    state["first_seen_at"] = timestamp
                    state["observation_count"] = 1
                else:
                    state["first_seen_at"] = None
                    state["observation_count"] = 0

            if self._is_recovered(state, temperature):
                if state["sustained_emitted"]:
                    duration = (
                        (
                            timestamp - state["first_seen_at"]
                        ).total_seconds()
                        if state["first_seen_at"] is not None
                        else 0.0
                    )

                    self._emit(
                        {
                            "anomaly_type": self._sustained_type(
                                state["condition"]
                            ),
                            "condition": state["condition"],
                            "status": "RECOVERED",
                            "container_id": container_id,
                            "first_seen_at": (
                                self._iso(state["first_seen_at"])
                                if state["first_seen_at"] is not None
                                else None
                            ),
                            "last_seen_at": self._iso(
                                state["last_seen_at"]
                            ),
                            "recovered_at": self._iso(timestamp),
                            "latest_temperature_c": temperature,
                            "duration_seconds": duration,
                            "observation_count": state["observation_count"],
                            "recovery_hysteresis_c": (
                                self._recovery_hysteresis_c
                            ),
                        },
                        events,
                    )

                self._breaches.pop(container_id)
                state = None

            elif condition != state["condition"]:
                # The reading has returned inside the product range but
                # has not crossed the wider hysteresis recovery boundary.
                # Keep the lifecycle alert latched, but stop the sustained
                # breach clock until an actual out-of-range reading resumes.
                if state["sustained_emitted"]:
                    duration = (
                        (
                            timestamp - state["first_seen_at"]
                        ).total_seconds()
                        if state["first_seen_at"] is not None
                        else 0.0
                    )

                    self._emit(
                        {
                            "anomaly_type": self._sustained_type(
                                state["condition"]
                            ),
                            "condition": state["condition"],
                            "status": "RECOVERED",
                            "recovery_reason": (
                                "TEMPERATURE_RETURNED_TO_PRODUCT_RANGE"
                            ),
                            "container_id": container_id,
                            "recovered_at": self._iso(timestamp),
                            "latest_temperature_c": temperature,
                            "duration_seconds": duration,
                            "observation_count": state["observation_count"],
                        },
                        events,
                    )

                state["first_seen_at"] = None
                state["observation_count"] = 0
                state["sustained_emitted"] = False
                state["critical_emitted"] = False
                state["last_seen_at"] = timestamp
                state["latest_value"] = temperature

            else:
                # Still outside the same product boundary. Start a fresh
                # continuity window after recovery-band pauses or telemetry
                # gaps; otherwise extend the current observed run.
                if state["first_seen_at"] is None:
                    state["first_seen_at"] = timestamp
                    state["observation_count"] = 1
                elif not gap_reset:
                    state["observation_count"] += 1

                state["last_seen_at"] = timestamp
                state["latest_value"] = temperature

                # Emit the sustained warning once the configured duration
                # has been reached.
                if (
                    not state["sustained_emitted"]
                    and (
                        timestamp - state["first_seen_at"]
                    ).total_seconds()
                    >= self._sustained_duration_seconds
                ):
                    state["sustained_emitted"] = True

                    self._emit(
                        {
                            "anomaly_type": self._sustained_type(
                                state["condition"]
                            ),
                            "condition": state["condition"],
                            "status": "SUSTAINED",
                            "severity": "WARNING",
                            "container_id": container_id,
                            "first_seen_at": self._iso(
                                state["first_seen_at"]
                            ),
                            "last_seen_at": self._iso(
                                timestamp
                            ),
                            "duration_seconds": (
                                timestamp - state["first_seen_at"]
                            ).total_seconds(),
                            "observation_count": state["observation_count"],
                            "latest_temperature_c": temperature,
                            "recommended_min": state["recommended_min"],
                            "recommended_max": state["recommended_max"],
                            "notification_required": True,
                            "continuity_reset_count": (
                                state["continuity_reset_count"]
                            ),
                        },
                        events,
                    )

                # Escalate an uninterrupted sustained breach to CRITICAL.
                if (
                    state["sustained_emitted"]
                    and not state["critical_emitted"]
                    and (
                        timestamp - state["first_seen_at"]
                    ).total_seconds()
                    >= self._critical_duration_seconds
                ):
                    state["critical_emitted"] = True

                    self._emit(
                        {
                            "anomaly_type": self._sustained_type(
                                state["condition"]
                            ),
                            "condition": state["condition"],
                            "status": "ESCALATED",
                            "severity": "CRITICAL",
                            "container_id": container_id,
                            "first_seen_at": self._iso(
                                state["first_seen_at"]
                            ),
                            "last_seen_at": self._iso(timestamp),
                            "duration_seconds": (
                                timestamp - state["first_seen_at"]
                            ).total_seconds(),
                            "observation_count": state["observation_count"],
                            "latest_temperature_c": temperature,
                            "notification_required": True,
                            "critical_duration_seconds": (
                                self._critical_duration_seconds
                            ),
                        },
                        events,
                    )

        if state is None and condition is not None:
            self._start_breach(
                container_id,
                timestamp,
                temperature,
                condition,
                product_reference,
            )

        self._last_observations[container_id] = {
            "timestamp": timestamp,
            "temperature_c": temperature,
        }

        return [dict(record) for record in events]

    @staticmethod
    def _sustained_type(condition):
        if condition == "ABOVE_MAXIMUM":
            return "TEMP_HIGH_SUSTAINED"

        return "TEMP_LOW_SUSTAINED"

    def get_active_temperature_alert(self, container_id):
        """Return a lifecycle-compatible latched temperature alert, if any.

        This keeps the existing lifecycle alert open until the temperature
        crosses the configured recovery hysteresis boundary.
        """
        if not isinstance(container_id, str) or not container_id.strip():
            raise ValueError(
                "container_id must be a non-empty string"
            )

        state = self._breaches.get(container_id.strip().upper())

        if state is None:
            return None

        return {
            "parameter": "temperature_c",
            "severity": (
                "CRITICAL" if state["critical_emitted"] else "WARNING"
            ),
            "condition": state["condition"],
            "observed_value": state["latest_value"],
            "recommended_min": state["recommended_min"],
            "recommended_max": state["recommended_max"],
        }

    @property
    def active_anomalies(self):
        """Return a copy of active temperature breach state by container."""
        return {
            key: dict(value)
            for key, value in self._breaches.items()
        }

    @property
    def history(self):
        """Return copies of emitted sustained, rate and data-quality events."""
        return tuple(
            dict(record)
            for record in self._history
        )