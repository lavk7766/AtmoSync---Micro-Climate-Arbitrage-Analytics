
"""Kafka producer for AtmoSync alert lifecycle events.

Publishes standardized alert events to a dedicated Kafka topic.
Uses the existing TelemetryProducer infrastructure so that broker
acknowledgement, serialization and retry settings remain consistent.

Alert messages are separate from the nine-field telemetry schema.
"""

from collections.abc import Mapping
from datetime import datetime
import json
import math

from kafka_client.kafka_config import ALERT_TOPIC
from kafka_client.producer import TelemetryProducer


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

REQUIRED_FIELDS = (
    "alert_event_id",
    "episode_id",
    "container_id",
    "parameter",
    "alert_type",
    "status",
    "severity",
    "event_ts",
    "simulator_run_id",
)

OPTIONAL_NUMERIC_FIELDS = (
    "observed_value",
    "recommended_min",
    "recommended_max",
)


class AlertEventProducer:
    """Publish validated alert events to Kafka."""

    def __init__(self, producer=None):
        self.topic = ALERT_TOPIC

        self._producer = (
            producer
            if producer is not None
            else TelemetryProducer(topic=self.topic)
        )

    @staticmethod
    def _validate_timestamp(value, field_name):
        if not isinstance(value, str) or not value.strip():
            raise ValueError(
                f"{field_name} must be an ISO 8601 timestamp"
            )

        try:
            parsed = datetime.fromisoformat(
                value.strip().replace("Z", "+00:00")
            )
        except ValueError as exc:
            raise ValueError(
                f"{field_name} must be a valid ISO 8601 timestamp"
            ) from exc

        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError(
                f"{field_name} must include a timezone"
            )

    @staticmethod
    def validate_event(event):
        """Validate the alert event contract.

        Returns None for valid events and raises a descriptive exception
        for invalid events.
        """
        if not isinstance(event, Mapping):
            raise TypeError("Alert event must be a mapping")

        for field in REQUIRED_FIELDS:
            value = event.get(field)

            if not isinstance(value, str) or not value.strip():
                raise ValueError(
                    f"Missing or invalid required field: {field}"
                )

        if event["status"] not in ALLOWED_STATUSES:
            raise ValueError(
                f"Unsupported alert status: {event['status']}"
            )

        if event["severity"] not in ALLOWED_SEVERITIES:
            raise ValueError(
                f"Unsupported alert severity: {event['severity']}"
            )

        if not isinstance(event["notification_required"], bool):
            raise ValueError(
                "notification_required must be a boolean"
            )

        AlertEventProducer._validate_timestamp(
            event["event_ts"],
            "event_ts",
        )

        for field in (
            "first_seen_at",
            "last_seen_at",
            "recovered_at",
        ):
            value = event.get(field)

            if value is not None:
                AlertEventProducer._validate_timestamp(
                    value,
                    field,
                )

        for field in OPTIONAL_NUMERIC_FIELDS:
            value = event.get(field)

            if value is not None and (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
            ):
                raise ValueError(
                    f"{field} must be a finite numeric value or None"
                )

        recommended_min = event.get("recommended_min")
        recommended_max = event.get("recommended_max")

        if (
            recommended_min is not None
            and recommended_max is not None
            and recommended_min > recommended_max
        ):
            raise ValueError(
                "recommended_min cannot exceed recommended_max"
            )

        event_payload = event.get("event_payload")

        if not isinstance(event_payload, Mapping):
            raise ValueError(
                "event_payload must be a mapping"
            )

        if (
            event_payload.get("alert_event_id")
            != event["alert_event_id"]
        ):
            raise ValueError(
                "event_payload alert_event_id must match the top-level ID"
            )

        # Reject non-JSON values and non-standard NaN/Infinity constants
        # before handing the event to the Kafka serializer.
        try:
            json.dumps(
                dict(event),
                allow_nan=False,
            )
        except (TypeError, ValueError) as exc:
            raise ValueError(
                "Alert event must contain JSON-serializable values"
            ) from exc

        return None

    def send_event(self, event):
        """Validate and synchronously publish one alert event.

        Returns the Kafka producer metadata after broker acknowledgement.
        Publishing failures are propagated to the caller.
        """
        self.validate_event(event)

        return self._producer.send_event(dict(event))

    def close(self):
        """Flush and close the underlying Kafka producer."""
        self._producer.close()
