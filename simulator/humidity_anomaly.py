
"""Stateful, product-aware humidity anomaly monitoring.

Tracks continuous humidity excursions against product-specific reference
ranges, emits sustained-breach events and applies recovery hysteresis.

A telemetry gap resets continuity. The temperature monitor is responsible
for emitting the shared telemetry-gap data-quality event, avoiding duplicate
gap notifications for the same container and timestamp.

Defaults are prototype engineering settings, not certified food-safety limits.
"""

from collections.abc import Mapping
from datetime import datetime, timezone
import math

from simulator.product_reference import ProductReference


class HumidityAnomalyMonitor:
    """Track humidity excursions independently for each container."""

    def __init__(
        self,
        sustained_duration_seconds=60.0,
        recovery_hysteresis_pct=1.0,
        critical_duration_seconds=300.0,
        max_telemetry_gap_seconds=10.0,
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

        self._recovery_hysteresis_pct = self._non_negative_number(
            recovery_hysteresis_pct,
            "recovery_hysteresis_pct",
        )

        self._max_telemetry_gap_seconds = self._positive_number(
            max_telemetry_gap_seconds,
            "max_telemetry_gap_seconds",
        )

        self._breaches = {}
        self._last_observations = {}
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
    def _validate_humidity(value):
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
            or not 0 <= value <= 100
        ):
            raise ValueError(
                "humidity_pct must be a finite number between 0 and 100"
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

    def _actual_condition(self, humidity, product_reference):
        if humidity > product_reference.humidity_max_pct:
            return "ABOVE_MAXIMUM"

        if humidity < product_reference.humidity_min_pct:
            return "BELOW_MINIMUM"

        return None

    def _effective_recovery_hysteresis(self, state):
        """Keep the recovery margin within half the product range.

        Zero-width reference ranges receive zero hysteresis because there
        is no interior range in which to place a recovery boundary.
        """
        range_width = (
            state["recommended_max"] - state["recommended_min"]
        )

        return min(
            self._recovery_hysteresis_pct,
            range_width / 2.0,
        )

    def _is_recovered(self, state, humidity):
        hysteresis = self._effective_recovery_hysteresis(state)

        if state["condition"] == "ABOVE_MAXIMUM":
            return humidity <= (
                state["recommended_max"] - hysteresis
            )

        return humidity >= (
            state["recommended_min"] + hysteresis
        )

    def _start_breach(
        self,
        container_id,
        timestamp,
        humidity,
        condition,
        product_reference,
    ):
        self._breaches[container_id] = {
            "container_id": container_id,
            "condition": condition,
            "first_seen_at": timestamp,
            "last_seen_at": timestamp,
            "latest_value": humidity,
            "observation_count": 1,
            "sustained_emitted": False,
            "critical_emitted": False,
            "continuity_reset_count": 0,
            "recommended_min": product_reference.humidity_min_pct,
            "recommended_max": product_reference.humidity_max_pct,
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
        """Restore unresolved humidity breaches after a restart."""
        if not isinstance(episodes, (list, tuple)):
            raise TypeError("episodes must be a list or tuple")

        if not isinstance(product_references, Mapping):
            raise TypeError("product_references must be a mapping")

        timestamp = self._parse_timestamp(restored_at)
        restored = 0

        for record in episodes:
            if not isinstance(record, Mapping):
                raise TypeError("Each episode must be a mapping")

            if record.get("parameter") != "humidity_pct":
                continue
            if record.get("alert_type") not in {
                "HUMIDITY_HIGH",
                "HUMIDITY_LOW",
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
                    f"Invalid restored humidity condition: {condition}"
                )

            severity = str(record.get("severity", "")).upper()

            if severity not in {"WARNING", "CRITICAL"}:
                raise ValueError(
                    f"Invalid restored humidity severity: {severity}"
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
                else product_reference.humidity_min_pct
            )
            recommended_max = (
                record.get("recommended_max")
                if record.get("recommended_max") is not None
                else product_reference.humidity_max_pct
            )

            if recommended_min > recommended_max:
                raise ValueError(
                    "Restored humidity minimum exceeds maximum"
                )

            if container_id in self._breaches:
                raise ValueError(
                    f"Humidity breach already exists for {container_id}"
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

            self._last_observations.pop(container_id, None)

            restored += 1

        return restored
    def _emit(self, record, events):
        snapshot = dict(record)
        events.append(snapshot)
        self._history.append(dict(snapshot))

    def process_event(self, event, product_reference):
        """Process one telemetry event and return new anomaly events.

        Emits sustained high/low humidity events, critical escalations,
        and recovery or interruption transitions.

        Initial threshold warnings are supplied to the alert lifecycle
        through get_active_humidity_alert().
        """
        if not isinstance(event, Mapping):
            raise TypeError("Event must be a mapping")

        if not isinstance(product_reference, ProductReference):
            raise TypeError(
                "product_reference must be a ProductReference"
            )

        container_id = self._container_id(event)
        timestamp = self._parse_timestamp(event.get("timestamp"))
        humidity = self._validate_humidity(event.get("humidity_pct"))

        previous = self._last_observations.get(container_id)

        if previous is not None and timestamp <= previous["timestamp"]:
            raise ValueError(
                "Humidity event timestamps must increase strictly per container"
            )

        gap_seconds = None

        if previous is not None:
            gap_seconds = (
                timestamp - previous["timestamp"]
            ).total_seconds()

        events = []
        state = self._breaches.get(container_id)

        if state is not None:
            reference_changed = (
                state["recommended_min"]
                != product_reference.humidity_min_pct
                or state["recommended_max"]
                != product_reference.humidity_max_pct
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
                            "recovery_reason": "PRODUCT_REFERENCE_CHANGED",
                            "container_id": container_id,
                            "recovered_at": self._iso(timestamp),
                            "latest_humidity_pct": humidity,
                            "duration_seconds": (
                                timestamp - state["first_seen_at"]
                            ).total_seconds(),
                        },
                        events,
                    )

                self._breaches.pop(container_id, None)
                state = None

        condition = self._actual_condition(
            humidity,
            product_reference,
        )

        if state is not None:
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

            if self._is_recovered(state, humidity):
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
                            "latest_humidity_pct": humidity,
                            "duration_seconds": duration,
                            "observation_count": state["observation_count"],
                            "recovery_hysteresis_pct": (
                                self._effective_recovery_hysteresis(state)
                            ),
                        },
                        events,
                    )

                self._breaches.pop(container_id)
                state = None

            elif condition != state["condition"]:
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
                                "HUMIDITY_RETURNED_TO_PRODUCT_RANGE"
                            ),
                            "container_id": container_id,
                            "recovered_at": self._iso(timestamp),
                            "latest_humidity_pct": humidity,
                            "duration_seconds": duration,
                            "observation_count": state["observation_count"],
                        },
                        events,
                    )

                # The lifecycle alert remains latched, but the sustained
                # and critical timers pause until another out-of-range
                # reading occurs.
                state["first_seen_at"] = None
                state["observation_count"] = 0
                state["sustained_emitted"] = False
                state["critical_emitted"] = False
                state["last_seen_at"] = timestamp
                state["latest_value"] = humidity

            else:
                if state["first_seen_at"] is None:
                    state["first_seen_at"] = timestamp
                    state["observation_count"] = 1
                elif not gap_reset:
                    state["observation_count"] += 1

                state["last_seen_at"] = timestamp
                state["latest_value"] = humidity

                duration = (
                    timestamp - state["first_seen_at"]
                ).total_seconds()

                # Emit a sustained WARNING once the configured duration
                # has been reached.
                if (
                    not state["sustained_emitted"]
                    and duration >= self._sustained_duration_seconds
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
                            "last_seen_at": self._iso(timestamp),
                            "duration_seconds": duration,
                            "observation_count": state["observation_count"],
                            "latest_humidity_pct": humidity,
                            "recommended_min": state["recommended_min"],
                            "recommended_max": state["recommended_max"],
                            "notification_required": True,
                            "continuity_reset_count": (
                                state["continuity_reset_count"]
                            ),
                            "recovery_hysteresis_pct": (
                                self._effective_recovery_hysteresis(state)
                            ),
                        },
                        events,
                    )

                # Escalate an uninterrupted sustained breach to CRITICAL.
                if (
                    state["sustained_emitted"]
                    and not state["critical_emitted"]
                    and duration >= self._critical_duration_seconds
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
                            "duration_seconds": duration,
                            "observation_count": state["observation_count"],
                            "latest_humidity_pct": humidity,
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
                humidity,
                condition,
                product_reference,
            )

        self._last_observations[container_id] = {
            "timestamp": timestamp,
            "humidity_pct": humidity,
        }

        return [dict(record) for record in events]

    @staticmethod
    def _sustained_type(condition):
        if condition == "ABOVE_MAXIMUM":
            return "HUMIDITY_HIGH_SUSTAINED"

        return "HUMIDITY_LOW_SUSTAINED"

    def get_active_humidity_alert(self, container_id):
        """Return a lifecycle-compatible latched humidity alert, if any."""
        if not isinstance(container_id, str) or not container_id.strip():
            raise ValueError("container_id must be a non-empty string")

        state = self._breaches.get(container_id.strip().upper())

        if state is None:
            return None

        return {
            "parameter": "humidity_pct",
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
        """Return a copy of active humidity breach state by container."""
        return {
            key: dict(value)
            for key, value in self._breaches.items()
        }

    @property
    def history(self):
        """Return copies of emitted sustained and recovery events."""
        return tuple(
            dict(record)
            for record in self._history
        )
