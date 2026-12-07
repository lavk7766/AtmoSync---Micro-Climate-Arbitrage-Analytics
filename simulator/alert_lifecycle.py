from collections.abc import Mapping
from datetime import datetime, timezone


class AlertLifecycleManager:
    """
    Track new, ongoing and recovered alerts during a simulator run.

    Active threshold-alert state can be restored from PostgreSQL
    using restore_active_alerts() when the simulator restarts.
    """

    def __init__(self):
        self._active_alerts = {}
        self._history = []

    @property
    def active_alerts(self):
        """Return a copy of currently active alerts."""
        return {
            key: dict(record)
            for key, record in self._active_alerts.items()
        }

    @property
    def history(self):
        """Return recorded NEW and RECOVERED transitions."""
        return tuple(dict(record) for record in self._history)

    @staticmethod
    def _normalize_timestamp(value):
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

        return (
            parsed.astimezone(timezone.utc)
            .isoformat()
            .replace("+00:00", "Z")
        )

    def restore_active_alerts(self, episodes):
        """Restore unresolved temperature and humidity threshold alerts."""

        if not isinstance(episodes, (list, tuple)):
            raise TypeError("episodes must be a list or tuple")

        allowed_alert_types = {
            "temperature_c": {"TEMP_HIGH", "TEMP_LOW"},
            "humidity_pct": {"HUMIDITY_HIGH", "HUMIDITY_LOW"},
        }

        active_statuses = {
            "NEW",
            "ONGOING",
            "SUSTAINED",
            "ESCALATED",
            "INTERRUPTED",
            "ACKNOWLEDGED",
        }

        restored = 0

        for episode in episodes:
            if not isinstance(episode, Mapping):
                raise TypeError("Each episode must be a mapping")

            parameter = episode.get("parameter")

            # Only temperature and humidity threshold alerts belong
            # to this lifecycle manager.
            if parameter not in (
                "temperature_c",
                "humidity_pct",
            ):
                continue

            # Exclude other alert types, such as rate-of-change alerts.
            if episode.get("alert_type") not in allowed_alert_types[parameter]:
                continue

            status = episode.get("status")

            if status in {
                "RECOVERED",
                "RESOLVED",
                "OBSERVED",
            }:
                continue

            if status not in active_statuses:
                raise ValueError(
                    f"Unsupported restored alert status: {status}"
                )

            container_id = episode.get("container_id")

            if (
                not isinstance(container_id, str)
                or not container_id.strip()
            ):
                raise ValueError(
                    "Invalid restored container_id"
                )

            container_id = container_id.strip().upper()

            severity = str(
                episode.get("severity", "")
            ).upper()

            if severity not in ("WARNING", "CRITICAL"):
                raise ValueError(
                    f"Invalid restored severity: {severity}"
                )

            condition = episode.get("condition")

            if condition not in (
                "ABOVE_MAXIMUM",
                "BELOW_MINIMUM",
            ):
                raise ValueError(
                    f"Invalid restored condition: {condition}"
                )

            first_seen_value = episode.get("first_seen_at")

            if first_seen_value is None:
                raise ValueError(
                    "Restored episode must contain first_seen_at"
                )

            first_seen_at = self._normalize_timestamp(
                first_seen_value
            )

            last_seen_at = self._normalize_timestamp(
                episode.get("last_seen_at") or first_seen_value
            )

            key = (container_id, parameter)

            restored_record = {
                "container_id": container_id,
                "parameter": parameter,
                "severity": severity,
                "condition": condition,
                "first_seen_at": first_seen_at,
                "last_seen_at": last_seen_at,
                "latest_value": episode.get("observed_value"),
                "recommended_min": episode.get("recommended_min"),
                "recommended_max": episode.get("recommended_max"),
                "observation_count": 1,
                "status": "ACTIVE",
            }

            existing = self._active_alerts.get(key)

            if existing is not None:
                raise ValueError(
                    f"Alert already exists for {container_id} "
                    f"and {parameter}"
                )

            self._active_alerts[key] = restored_record
            restored += 1

        return restored

    def process_event(self, event, alert_result):
        """
        Update alert state using one validated telemetry event.

        Returns transition records:
        - NEW: first out-of-range observation.
        - ONGOING: repeated out-of-range observation.
        - RECOVERED: previously active parameter is now in range.
        """
        if not isinstance(event, Mapping):
            raise TypeError("Event must be a mapping")

        if not isinstance(alert_result, Mapping):
            raise TypeError("Alert result must be a mapping")

        container_id = event.get("container_id")

        if not isinstance(container_id, str) or not container_id.strip():
            raise ValueError("Event must contain a valid container_id")

        container_id = container_id.strip().upper()
        timestamp = self._normalize_timestamp(event.get("timestamp"))

        alerts = alert_result.get("alerts")

        if not isinstance(alerts, (list, tuple)):
            raise TypeError("Alert result must contain an alerts list")

        current_keys = set()
        transitions = []

        for alert in alerts:
            if not isinstance(alert, Mapping):
                raise TypeError("Each alert must be a mapping")

            parameter = alert.get("parameter")

            if parameter not in ("temperature_c", "humidity_pct"):
                raise ValueError("Unsupported alert parameter")

            key = (container_id, parameter)

            if key in current_keys:
                raise ValueError(
                    f"Duplicate alert parameter in event: {parameter}"
                )

            current_keys.add(key)

            record = self._active_alerts.get(key)

            if record is None:
                record = {
                    "container_id": container_id,
                    "parameter": parameter,
                    "severity": alert["severity"],
                    "condition": alert["condition"],
                    "first_seen_at": timestamp,
                    "last_seen_at": timestamp,
                    "latest_value": alert["observed_value"],
                    "recommended_min": alert["recommended_min"],
                    "recommended_max": alert["recommended_max"],
                    "observation_count": 1,
                    "status": "ACTIVE",
                }

                self._active_alerts[key] = record

                transition = {
                    **record,
                    "status": "NEW",
                    "notification_required": True,
                }

                self._history.append(dict(transition))

            else:
                record.update({
                    "severity": alert["severity"],
                    "condition": alert["condition"],
                    "last_seen_at": timestamp,
                    "latest_value": alert["observed_value"],
                    "recommended_min": alert["recommended_min"],
                    "recommended_max": alert["recommended_max"],
                    "observation_count": record["observation_count"] + 1,
                })

                transition = {
                    **record,
                    "status": "ONGOING",
                    "notification_required": False,
                }

            transitions.append(transition)

        # Any previously active alert for this container that is
        # absent from the current evaluation has recovered.
        for key, record in list(self._active_alerts.items()):
            if key[0] != container_id or key in current_keys:
                continue

            recovered_record = {
                **record,
                "status": "RECOVERED",
                "recovered_at": timestamp,
                "recovery_value": event.get(record["parameter"]),
                "notification_required": True,
            }

            self._active_alerts.pop(key)

            self._history.append(dict(recovered_record))
            transitions.append(recovered_record)

        return transitions