
"""Unified alert event management for AtmoSync.

Normalizes temperature, humidity and sensor-freshness transitions into
a common event contract suitable for Kafka and PostgreSQL persistence.

Alert event IDs and episode IDs are deterministic, allowing repeated
processing of the same transition to produce the same identifiers.

This component maintains in-memory episode state. Durable restoration
of active episodes from PostgreSQL is a separate integration step.
"""

from collections.abc import Mapping
from datetime import datetime, timezone
import math
from uuid import NAMESPACE_URL, uuid4, uuid5


ALLOWED_STATUSES = {
    "NEW",
    "ONGOING",
    "SUSTAINED",
    "ESCALATED",
    "INTERRUPTED",
    "RECOVERED",
    "OBSERVED",
    "ACKNOWLEDGED",
    "RESOLVED",
}

ALLOWED_SEVERITIES = {
    "INFO",
    "WARNING",
    "CRITICAL",
}

PERSISTED_STATUSES = ALLOWED_STATUSES - {"ONGOING"}


class AlertEventManager:
    """Convert existing monitor transitions into persistent alert events."""

    def __init__(self, simulator_run_id=None):
        if simulator_run_id is None:
            simulator_run_id = str(uuid4())

        if (
            not isinstance(simulator_run_id, str)
            or not simulator_run_id.strip()
        ):
            raise ValueError(
                "simulator_run_id must be a non-empty string"
            )

        self.simulator_run_id = simulator_run_id.strip()
        self._active_episodes = {}
        self._history = []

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
                    "Alert timestamp must be valid ISO 8601"
                ) from exc

        else:
            raise ValueError(
                "Alert timestamp must be a datetime or ISO 8601 string"
            )

        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError(
                "Alert timestamp must include a timezone"
            )

        return parsed.astimezone(timezone.utc)

    @staticmethod
    def _iso(value):
        return value.isoformat().replace("+00:00", "Z")

    @staticmethod
    def _container_id(record):
        value = record.get("container_id")

        if not isinstance(value, str) or not value.strip():
            raise ValueError(
                "Alert must contain a valid container_id"
            )

        return value.strip().upper()

    @staticmethod
    def _parameter(record):
        parameter = record.get("parameter")

        if parameter in (
            "temperature_c",
            "humidity_pct",
            "sensor_freshness",
        ):
            return parameter

        anomaly_type = str(record.get("anomaly_type", "")).upper()

        if anomaly_type.startswith("TEMP_"):
            return "temperature_c"

        if anomaly_type.startswith("HUMIDITY_"):
            return "humidity_pct"

        if anomaly_type.startswith("SENSOR_"):
            return "sensor_freshness"

        raise ValueError(
            "Unable to determine alert parameter"
        )

    @staticmethod
    def _alert_type(record, parameter):
        anomaly_type = record.get("alert_type") or record.get(
            "anomaly_type"
        )

        if isinstance(anomaly_type, str) and anomaly_type.strip():
            alert_type = anomaly_type.strip().upper()

            # Sustained breaches belong to the original threshold incident.
            if alert_type.endswith("_SUSTAINED"):
                alert_type = alert_type[:-len("_SUSTAINED")]

            return alert_type

        condition = str(record.get("condition", "")).upper()

        prefixes = {
            "temperature_c": "TEMP",
            "humidity_pct": "HUMIDITY",
            "sensor_freshness": "SENSOR",
        }

        prefix = prefixes[parameter]

        if parameter == "sensor_freshness":
            return "SENSOR_STALE"

        if condition == "ABOVE_MAXIMUM":
            return f"{prefix}_HIGH"

        if condition == "BELOW_MINIMUM":
            return f"{prefix}_LOW"

        raise ValueError(
            "Unable to determine alert_type"
        )

    @staticmethod
    def _number_or_none(value, field_name):
        if value is None:
            return None

        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
        ):
            raise ValueError(
                f"{field_name} must be a finite numeric value or None"
            )

        return float(value)

    @staticmethod
    def _optional_timestamp(record, field_name):
        value = record.get(field_name)

        if value is None:
            return None

        return AlertEventManager._iso(
            AlertEventManager._parse_timestamp(value)
        )

    def _event_timestamp(self, record, source_event):
        for field in (
            "recovered_at",
            "interrupted_at",
            "detected_at",
            "timestamp",
            "last_seen_at",
            "event_ts",
        ):
            if record.get(field) is not None:
                return self._parse_timestamp(record[field])

        if (
            isinstance(source_event, Mapping)
            and source_event.get("timestamp") is not None
        ):
            return self._parse_timestamp(
                source_event["timestamp"]
            )

        raise ValueError(
            "Alert event must contain a usable event timestamp"
        )

    def _episode_key(self, container_id, parameter, alert_type):
        return container_id, parameter, alert_type

    def restore_active_episodes(self, episodes):
        """Restore unresolved alert episodes loaded from PostgreSQL."""
        if not isinstance(episodes, (list, tuple)):
            raise TypeError("episodes must be a list or tuple")

        restored = 0

        for record in episodes:
            if not isinstance(record, Mapping):
                raise TypeError("Each episode must be a mapping")

            status = record.get("status")

            if status not in ALLOWED_STATUSES or status in {
                "ONGOING",
                "RECOVERED",
                "RESOLVED",
                "OBSERVED",
            }:
                raise ValueError(
                    f"Cannot restore inactive alert status: {status}"
                )

            episode_id = record.get("episode_id")

            if not isinstance(episode_id, str) or not episode_id.strip():
                raise ValueError(
                    "Restored episode must contain a valid episode_id"
                )

            container_id = self._container_id(record)
            parameter = self._parameter(record)
            alert_type = self._alert_type(record, parameter)

            severity = str(record.get("severity", "")).upper()

            if severity not in ALLOWED_SEVERITIES:
                raise ValueError(
                    f"Invalid restored severity: {severity}"
                )

            first_seen = record.get("first_seen_at")

            if first_seen is None:
                raise ValueError(
                    "Restored episode must contain first_seen_at"
                )

            first_seen_at = self._iso(
                self._parse_timestamp(first_seen)
            )

            last_seen = record.get("last_seen_at") or first_seen

            last_seen_at = self._iso(
                self._parse_timestamp(last_seen)
            )

            key = self._episode_key(
                container_id,
                parameter,
                alert_type,
            )

            existing = self._active_episodes.get(key)

            if (
                existing is not None
                and existing["episode_id"] != episode_id
            ):
                raise ValueError(
                    "Conflicting active episodes for the same alert key"
                )

            self._active_episodes[key] = {
                "episode_id": episode_id.strip(),
                "container_id": container_id,
                "parameter": parameter,
                "alert_type": alert_type,
                "condition": record.get("condition"),
                "severity": severity,
                "first_seen_at": first_seen_at,
                "last_seen_at": last_seen_at,
                "status": status,
            }

            restored += 1

        return restored
    def _create_episode_id(
        self,
        container_id,
        parameter,
        alert_type,
        condition,
        first_seen_at,
    ):
        identity = "|".join(
            (
                self.simulator_run_id,
                container_id,
                parameter,
                alert_type,
                condition or "",
                first_seen_at,
            )
        )

        return str(uuid5(NAMESPACE_URL, identity))

    @staticmethod
    def _notification_required(record, status):
        supplied = record.get("notification_required")

        if supplied is not None:
            if not isinstance(supplied, bool):
                raise ValueError(
                    "notification_required must be a boolean"
                )
            return supplied

        return status in {
            "NEW",
            "SUSTAINED",
            "ESCALATED",
            "RECOVERED",
            "ACKNOWLEDGED",
            "RESOLVED",
        }

    def _normalize_record(self, record, source_event=None):
        if not isinstance(record, Mapping):
            raise TypeError("Alert transition must be a mapping")

        status = record.get("status")

        if status not in ALLOWED_STATUSES:
            raise ValueError(
                f"Unsupported alert status: {status}"
            )

        # Repeated telemetry observations do not create persistent rows.
        if status == "ONGOING":
            return None

        container_id = self._container_id(record)
        parameter = self._parameter(record)
        alert_type = self._alert_type(record, parameter)

        event_timestamp = self._event_timestamp(
            record,
            source_event,
        )

        event_ts = self._iso(event_timestamp)
        condition = record.get("condition")

        key = self._episode_key(
            container_id,
            parameter,
            alert_type,
        )

        state = self._active_episodes.get(key)

        supplied_first_seen = (
            record.get("first_seen_at")
            or record.get("stale_since")
        )

        if state is not None:
            first_seen_at = state["first_seen_at"]
        elif supplied_first_seen is None:
            first_seen_at = event_ts
        else:
            first_seen_at = self._iso(
                self._parse_timestamp(supplied_first_seen)
            )

        episode_id = (
            state["episode_id"]
            if state is not None
            else self._create_episode_id(
                container_id,
                parameter,
                alert_type,
                condition,
                first_seen_at,
            )
        )

        supplied_severity = record.get("severity")

        if supplied_severity is not None:
            severity = str(supplied_severity).upper()
        elif state is not None:
            severity = state["severity"]
        elif status == "OBSERVED":
            severity = "INFO"
        else:
            severity = "WARNING"

        if severity not in ALLOWED_SEVERITIES:
            raise ValueError(
                f"Unsupported alert severity: {severity}"
            )

        last_seen_at = (
            record.get("last_seen_at")
            or record.get("last_valid_event_at")
            or (state["last_seen_at"] if state else None)
            or event_ts
        )

        last_seen_at = self._iso(
            self._parse_timestamp(last_seen_at)
        )

        recovered_at = None

        if status == "RECOVERED":
            recovered_at = self._iso(
                self._parse_timestamp(
                    record.get("recovered_at", event_ts)
                )
            )

        observed_value = None

        for field in (
            "observed_value",
            "latest_value",
            "latest_temperature_c",
            "latest_humidity_pct",
            "recovery_value",
            "age_seconds",
        ):
            if record.get(field) is not None:
                observed_value = record[field]
                break

        if (
            observed_value is None
            and isinstance(source_event, Mapping)
        ):
            observed_value = source_event.get(parameter)

        observed_value = self._number_or_none(
            observed_value,
            "observed_value",
        )

        recommended_min = self._number_or_none(
            record.get("recommended_min"),
            "recommended_min",
        )

        recommended_max = self._number_or_none(
            record.get("recommended_max"),
            "recommended_max",
        )

        source_event_id = record.get("source_event_id")

        if (
            source_event_id is None
            and isinstance(source_event, Mapping)
            and source_event.get("container_id") is not None
            and self._container_id(source_event) == container_id
        ):
            source_event_id = source_event.get("event_id")

        if source_event_id is not None:
            if (
                not isinstance(source_event_id, str)
                or not source_event_id.strip()
            ):
                raise ValueError(
                    "source_event_id must be a non-empty string or None"
                )

            source_event_id = source_event_id.strip()

        first_seen_value = self._iso(
            self._parse_timestamp(first_seen_at)
        )

        event_identity = "|".join(
            (
                episode_id,
                status,
                alert_type,
                event_ts,
                source_event_id or "",
                str(record.get("recovery_reason") or ""),
                str(record.get("interruption_reason") or ""),
            )
        )

        alert_event_id = str(
            uuid5(NAMESPACE_URL, event_identity)
        )

        payload = {
            "alert_event_id": alert_event_id,
            "episode_id": episode_id,
            "source_event_id": source_event_id,
            "container_id": container_id,
            "parameter": parameter,
            "alert_type": alert_type,
            "status": status,
            "severity": severity,
            "condition": condition,
            "event_ts": event_ts,
            "first_seen_at": first_seen_value,
            "last_seen_at": last_seen_at,
            "recovered_at": recovered_at,
            "observed_value": observed_value,
            "recommended_min": recommended_min,
            "recommended_max": recommended_max,
            "notification_required": (
                self._notification_required(record, status)
            ),
            "recovery_reason": record.get("recovery_reason"),
            "interruption_reason": record.get(
                "interruption_reason"
            ),
            "simulator_run_id": self.simulator_run_id,
        }

        if status not in {"RECOVERED", "OBSERVED", "RESOLVED"}:
            self._active_episodes[key] = {
                "episode_id": episode_id,
                "container_id": container_id,
                "parameter": parameter,
                "alert_type": alert_type,
                "condition": condition,
                "severity": severity,
                "first_seen_at": first_seen_value,
                "last_seen_at": last_seen_at,
            }

        elif status in {"RECOVERED", "RESOLVED"}:
            self._active_episodes.pop(key, None)

        return {
            **payload,
            "event_payload": dict(payload),
        }


    def process(
        self,
        lifecycle_transitions=(),
        temperature_events=(),
        humidity_events=(),
        freshness_events=(),
        source_event=None,
    ):
        """Normalize monitor transitions into persistent alert events.

        Lifecycle transitions are processed first. If an anomaly monitor
        reports the same recovery during the same processing cycle, its
        duplicate is suppressed while preserving the lifecycle recovery.
        """
        collections = (
            lifecycle_transitions,
            temperature_events,
            humidity_events,
            freshness_events,
        )

        for records in collections:
            if not isinstance(records, (list, tuple)):
                raise TypeError(
                    "Transition collections must be lists or tuples"
                )

        recovered_keys = set()

        for transition in lifecycle_transitions:
            if not isinstance(transition, Mapping):
                raise TypeError(
                    "Lifecycle transition must be a mapping"
                )

            if transition.get("status") == "RECOVERED":
                container_id = self._container_id(transition)
                parameter = self._parameter(transition)
                alert_type = self._alert_type(
                    transition,
                    parameter,
                )

                recovered_keys.add(
                    self._episode_key(
                        container_id,
                        parameter,
                        alert_type,
                    )
                )

        # Never suppress lifecycle transitions themselves.
        all_transitions = list(lifecycle_transitions)

        # Suppress only duplicate monitor recovery events.
        for collection in (
            temperature_events,
            humidity_events,
            freshness_events,
        ):
            for transition in collection:
                if (
                    isinstance(transition, Mapping)
                    and transition.get("status") == "RECOVERED"
                ):
                    container_id = self._container_id(transition)
                    parameter = self._parameter(transition)
                    alert_type = self._alert_type(
                        transition,
                        parameter,
                    )

                    key = self._episode_key(
                        container_id,
                        parameter,
                        alert_type,
                    )

                    if key in recovered_keys:
                        continue

                all_transitions.append(transition)

        results = []

        for transition in all_transitions:
            normalized = self._normalize_record(
                transition,
                source_event=source_event,
            )

            if normalized is None:
                continue

            self._history.append(dict(normalized))
            results.append(dict(normalized))

        return results

    @property
    def active_episodes(self):
        """Return copies of currently active alert episodes."""
        return {
            key: dict(value)
            for key, value in self._active_episodes.items()
        }

    @property
    def history(self):
        """Return copies of emitted persistent alert event records."""
        return tuple(
            dict(record)
            for record in self._history
        )
    def restore_active_alerts(self, episodes):
        """Restore active temperature and humidity alerts."""
        if not isinstance(episodes, (list, tuple)):
            raise TypeError("episodes must be a list or tuple")

        restored = 0

        for episode in episodes:
            if not isinstance(episode, Mapping):
                raise TypeError("Each episode must be a mapping")

            container_id = episode.get("container_id")
            parameter = episode.get("parameter")

            if not isinstance(container_id, str) or not container_id.strip():
                raise ValueError("Invalid restored container_id")

            container_id = container_id.strip().upper()

            if parameter not in ("temperature_c", "humidity_pct"):
                continue

            severity = str(episode.get("severity", "")).upper()

            if severity not in ("WARNING", "CRITICAL"):
                raise ValueError(
                    f"Invalid restored severity: {severity}"
                )

            first_seen_at = self._normalize_timestamp(
                episode["first_seen_at"]
            )

            last_seen_at = self._normalize_timestamp(
                episode.get("last_seen_at") or episode["first_seen_at"]
            )

            key = (container_id, parameter)

            restored_record = {
                "container_id": container_id,
                "parameter": parameter,
                "severity": severity,
                "condition": episode.get("condition"),
                "first_seen_at": first_seen_at,
                "last_seen_at": last_seen_at,
                "latest_value": episode.get("observed_value"),
                "recommended_min": episode.get("recommended_min"),
                "recommended_max": episode.get("recommended_max"),
                "observation_count": 1,
                "status": "ACTIVE",
            }

            existing = self._active_alerts.get(key)

            if existing is not None and existing != restored_record:
                raise ValueError(
                    "Conflicting active lifecycle alert"
                )

            self._active_alerts[key] = restored_record
            restored += 1

        return restored