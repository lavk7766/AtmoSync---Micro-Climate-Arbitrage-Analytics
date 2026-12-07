
"""Monitor telemetry freshness independently for each container.

A container becomes stale when no valid telemetry arrives within the
configured warning interval. Continued absence escalates the alert to
CRITICAL. A valid event clears the stale state.

Thresholds are prototype operational-monitoring settings, not food-safety
limits.
"""

from collections.abc import Iterable, Mapping
from datetime import datetime, timedelta, timezone
import math


class SensorFreshnessMonitor:
    """Track the time since each container's last valid telemetry event."""

    def __init__(
        self,
        warning_after_seconds=15.0,
        critical_after_seconds=60.0,
    ):
        self._warning_after_seconds = self._positive_number(
            warning_after_seconds,
            "warning_after_seconds",
        )
        self._critical_after_seconds = self._positive_number(
            critical_after_seconds,
            "critical_after_seconds",
        )

        if (
            self._critical_after_seconds
            < self._warning_after_seconds
        ):
            raise ValueError(
                "critical_after_seconds must be greater than or equal "
                "to warning_after_seconds"
            )

        self._last_seen_at = {}
        self._stale_states = {}
        self._history = []

    @staticmethod
    def _positive_number(value, name):
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
            or value <= 0
        ):
            raise ValueError(
                f"{name} must be a finite positive number"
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
                    "Timestamp must be valid ISO 8601"
                ) from exc
        else:
            raise ValueError(
                "Timestamp must be a datetime or ISO 8601 string"
            )

        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError(
                "Timestamp must include a timezone"
            )

        return parsed.astimezone(timezone.utc)

    @staticmethod
    def _container_id(event):
        value = event.get("container_id")

        if not isinstance(value, str) or not value.strip():
            raise ValueError(
                "Event must contain a valid container_id"
            )

        return value.strip().upper()

    @staticmethod
    def _validate_container_id(value):
        if not isinstance(value, str) or not value.strip():
            raise ValueError(
                "Every registered container must have a valid ID"
            )

        return value.strip().upper()

    @staticmethod
    def _iso(value):
        return value.isoformat().replace("+00:00", "Z")

    def _emit(self, record, events):
        snapshot = dict(record)
        events.append(snapshot)
        self._history.append(dict(snapshot))
    def restore_last_seen(self, last_seen_by_container):
        """Restore the last valid telemetry timestamp for each container."""
        if not isinstance(last_seen_by_container, Mapping):
            raise TypeError(
                "last_seen_by_container must be a mapping"
            )

        restored = 0

        for container_id, value in last_seen_by_container.items():
            container_id = self._validate_container_id(container_id)
            timestamp = self._parse_timestamp(value)

            # PostgreSQL's persisted observation time is authoritative.
            self._last_seen_at[container_id] = timestamp
            restored += 1

        return restored

    def restore_active_stale_sensors(self, episodes):
        """Restore unresolved stale-sensor alerts from PostgreSQL."""
        if not isinstance(episodes, (list, tuple)):
            raise TypeError("episodes must be a list or tuple")

        restored = 0

        for record in episodes:
            if not isinstance(record, Mapping):
                raise TypeError("Each episode must be a mapping")

            if (
                record.get("parameter") != "sensor_freshness"
                and record.get("alert_type") != "SENSOR_STALE"
            ):
                continue

            status = record.get("status")

            if status in {"RECOVERED", "RESOLVED", "OBSERVED"}:
                continue

            if status not in {
                "NEW",
                "SUSTAINED",
                "ESCALATED",
                "INTERRUPTED",
                "ACKNOWLEDGED",
            }:
                raise ValueError(
                    f"Unsupported restored stale status: {status}"
                )

            container_id = self._validate_container_id(
                record.get("container_id")
            )

            severity = str(record.get("severity", "")).upper()

            if severity not in {"WARNING", "CRITICAL"}:
                raise ValueError(
                    f"Invalid restored stale severity: {severity}"
                )

            last_seen_value = (
                record.get("last_seen_at")
                or record.get("last_valid_event_at")
            )

            if last_seen_value is None:
                raise ValueError(
                    "Restored stale alert must contain last_seen_at"
                )

            last_seen = self._parse_timestamp(last_seen_value)

            first_seen_value = record.get("first_seen_at")

            if first_seen_value is None:
                raise ValueError(
                    "Restored stale alert must contain first_seen_at"
                )

            first_detected = self._parse_timestamp(first_seen_value)

            existing_last_seen = self._last_seen_at.get(container_id)

            if (
                existing_last_seen is None
                or last_seen > existing_last_seen
            ):
                self._last_seen_at[container_id] = last_seen

            if container_id in self._stale_states:
                raise ValueError(
                    f"Stale state already exists for {container_id}"
                )

            self._stale_states[container_id] = {
                "severity": severity,
                "first_detected_at": first_detected,
                "critical_emitted": severity == "CRITICAL",
            }

            restored += 1

        return restored
    def register_containers(self, container_ids, start_time):
        """Register containers at simulator startup.

        The startup time is used as the initial reference until each
        container produces its first valid telemetry event.
        """
        if (
            isinstance(container_ids, (str, bytes))
            or not isinstance(container_ids, Iterable)
        ):
            raise TypeError(
                "container_ids must be an iterable of container IDs"
            )

        timestamp = self._parse_timestamp(start_time)

        for value in container_ids:
            container_id = self._validate_container_id(value)

            # Do not reset an existing container's freshness state.
            self._last_seen_at.setdefault(
                container_id,
                timestamp,
            )


    def record_valid_event(self, event, observed_at=None):
        """Record valid telemetry and recover stale state if necessary.

        Freshness is measured using the observation time supplied by the
        simulator. When no observation time is supplied, the event timestamp
        is used instead.

        Invalid events must never be passed to this method.
        """
        if not isinstance(event, Mapping):
            raise TypeError("Event must be a mapping")

        container_id = self._container_id(event)

        timestamp = self._parse_timestamp(
            observed_at
            if observed_at is not None
            else event.get("timestamp")
        )

        previous_timestamp = self._last_seen_at.get(container_id)

        if previous_timestamp is not None:
            timestamp_moved_backwards = timestamp < previous_timestamp

            duplicate_event_timestamp = (
                observed_at is None
                and timestamp == previous_timestamp
            )

            if (
                timestamp_moved_backwards
                or duplicate_event_timestamp
            ):
                raise ValueError(
                    "Valid telemetry timestamps must not move backwards "
                    "or repeat when using event timestamps"
                )

        events = []

        stale_state = self._stale_states.pop(
            container_id,
            None,
        )

        if stale_state is not None:
            self._emit(
                {
                    "anomaly_type": "SENSOR_STALE",
                    "condition": "NO_VALID_TELEMETRY",
                    "status": "RECOVERED",
                    "severity": stale_state["severity"],
                    "container_id": container_id,
                    "last_valid_event_at": self._iso(
                        previous_timestamp
                    ),
                    "recovered_at": self._iso(timestamp),
                    "outage_duration_seconds": (
                        timestamp - previous_timestamp
                    ).total_seconds(),
                    "warning_after_seconds": (
                        self._warning_after_seconds
                    ),
                    "critical_after_seconds": (
                        self._critical_after_seconds
                    ),
                    "notification_required": True,
                },
                events,
            )

        self._last_seen_at[container_id] = timestamp

        return [dict(record) for record in events]


    def check_stale(self, current_time):
        """Check every registered container for stale telemetry.

        Returns only newly detected WARNING or CRITICAL transitions.
        Repeated checks do not produce duplicate alerts.
        """
        now = self._parse_timestamp(current_time)
        events = []

        for container_id, last_seen_at in self._last_seen_at.items():
            if now < last_seen_at:
                raise ValueError(
                    "Current time cannot precede the last valid event"
                )

            age_seconds = (
                now - last_seen_at
            ).total_seconds()

            stale_state = self._stale_states.get(container_id)

            # First stale transition: WARNING.
            if (
                age_seconds >= self._warning_after_seconds
                and stale_state is None
            ):
                stale_state = {
                    "severity": "WARNING",
                    "first_detected_at": now,
                    "critical_emitted": False,
                }

                self._stale_states[container_id] = stale_state

                self._emit(
                    {
                        "anomaly_type": "SENSOR_STALE",
                        "condition": "NO_VALID_TELEMETRY",
                        "status": "NEW",
                        "severity": "WARNING",
                        "container_id": container_id,
                        "last_valid_event_at": self._iso(
                            last_seen_at
                        ),
                        "stale_since": self._iso(
                            last_seen_at + timedelta(
                                seconds=self._warning_after_seconds
                            )
                        ),
                        "detected_at": self._iso(now),
                        "age_seconds": age_seconds,
                        "warning_after_seconds": (
                            self._warning_after_seconds
                        ),
                        "critical_after_seconds": (
                            self._critical_after_seconds
                        ),
                        "notification_required": True,
                    },
                    events,
                )

            # Continued absence: escalate to CRITICAL.
            if (
                age_seconds >= self._critical_after_seconds
                and stale_state is not None
                and not stale_state["critical_emitted"]
            ):
                stale_state["critical_emitted"] = True
                stale_state["severity"] = "CRITICAL"

                self._emit(
                    {
                        "anomaly_type": "SENSOR_STALE",
                        "condition": "NO_VALID_TELEMETRY",
                        "status": "ESCALATED",
                        "severity": "CRITICAL",
                        "container_id": container_id,
                        "last_valid_event_at": self._iso(
                            last_seen_at
                        ),
                        "detected_at": self._iso(now),
                        "age_seconds": age_seconds,
                        "critical_after_seconds": (
                            self._critical_after_seconds
                        ),
                        "notification_required": True,
                    },
                    events,
                )

        return [dict(record) for record in events]

    @property
    def active_stale_sensors(self):
        """Return a copy of currently stale sensor states."""
        return {
            container_id: dict(state)
            for container_id, state in self._stale_states.items()
        }

    @property
    def history(self):
        """Return a copy of all emitted freshness transitions."""
        return tuple(
            dict(record)
            for record in self._history
        )
