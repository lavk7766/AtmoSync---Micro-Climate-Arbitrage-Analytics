
import pytest

from simulator.alert_event_manager import AlertEventManager
from kafka_client.alert_producer import AlertEventProducer


def make_event():
    manager = AlertEventManager(simulator_run_id="RUN-001")

    transitions = manager.process(
        lifecycle_transitions=[
            {
                "container_id": "CONT001",
                "parameter": "temperature_c",
                "condition": "ABOVE_MAXIMUM",
                "severity": "WARNING",
                "status": "NEW",
                "first_seen_at": "2026-12-07T10:00:00Z",
                "last_seen_at": "2026-12-07T10:00:00Z",
                "latest_value": 8.0,
                "recommended_min": -1.0,
                "recommended_max": 4.0,
                "notification_required": True,
            }
        ]
    )

    return transitions[0]


class FakeProducer:
    def __init__(self):
        self.events = []
        self.closed = False
        self.metadata = object()

    def send_event(self, event):
        self.events.append(event)
        return self.metadata

    def close(self):
        self.closed = True


def test_valid_alert_event_passes_validation():
    event = make_event()

    assert AlertEventProducer.validate_event(event) is None


def test_alert_event_is_published_to_underlying_producer():
    fake = FakeProducer()
    producer = AlertEventProducer(producer=fake)
    event = make_event()

    metadata = producer.send_event(event)

    assert metadata is fake.metadata
    assert len(fake.events) == 1
    assert fake.events[0]["alert_event_id"] == (
        event["alert_event_id"]
    )
    assert fake.events[0]["container_id"] == "CONT001"


def test_producer_uses_dedicated_alert_topic():
    assert AlertEventProducer().topic == "container_alert_events"


def test_non_mapping_alert_event_is_rejected():
    with pytest.raises(TypeError, match="mapping"):
        AlertEventProducer.validate_event("invalid")


def test_missing_required_field_is_rejected():
    event = make_event()
    event.pop("episode_id")

    with pytest.raises(ValueError, match="episode_id"):
        AlertEventProducer.validate_event(event)


def test_unsupported_alert_status_is_rejected():
    event = make_event()
    event["status"] = "UNKNOWN"

    with pytest.raises(ValueError, match="status"):
        AlertEventProducer.validate_event(event)


def test_unsupported_alert_severity_is_rejected():
    event = make_event()
    event["severity"] = "EXTREME"

    with pytest.raises(ValueError, match="severity"):
        AlertEventProducer.validate_event(event)


def test_timezone_naive_event_timestamp_is_rejected():
    event = make_event()
    event["event_ts"] = "2026-12-07T10:00:00"

    with pytest.raises(ValueError, match="timezone"):
        AlertEventProducer.validate_event(event)


def test_notification_required_must_be_boolean():
    event = make_event()
    event["notification_required"] = "true"

    with pytest.raises(ValueError, match="boolean"):
        AlertEventProducer.validate_event(event)


def test_non_finite_observed_value_is_rejected():
    event = make_event()
    event["observed_value"] = float("nan")

    with pytest.raises(ValueError, match="observed_value"):
        AlertEventProducer.validate_event(event)


def test_invalid_recommended_range_is_rejected():
    event = make_event()
    event["recommended_min"] = 10.0
    event["recommended_max"] = 5.0

    with pytest.raises(ValueError, match="recommended_min"):
        AlertEventProducer.validate_event(event)


def test_event_payload_must_match_alert_event_id():
    event = make_event()
    event["event_payload"]["alert_event_id"] = "DIFFERENT-ID"

    with pytest.raises(ValueError, match="alert_event_id"):
        AlertEventProducer.validate_event(event)


def test_producer_close_closes_underlying_producer():
    fake = FakeProducer()
    producer = AlertEventProducer(producer=fake)

    producer.close()

    assert fake.closed is True


def test_invalid_event_is_not_published():
    fake = FakeProducer()
    producer = AlertEventProducer(producer=fake)

    event = make_event()
    event["severity"] = "EXTREME"

    with pytest.raises(ValueError):
        producer.send_event(event)

    assert fake.events == []
