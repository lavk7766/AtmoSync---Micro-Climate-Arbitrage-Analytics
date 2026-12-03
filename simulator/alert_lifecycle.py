
from collections.abc import Mapping
from datetime import datetime, timezone


class AlertLifecycleManager:
    """
    Track new, ongoing and recovered alerts during a simulator run.

    Notifications are required for NEW and RECOVERED transitions.
    ONGOING readings update the active alert without another notification.

    State is held in memory and is not persisted across restarts.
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
