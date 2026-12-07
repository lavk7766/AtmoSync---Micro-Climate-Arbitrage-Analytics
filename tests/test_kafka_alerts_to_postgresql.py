
import json
from types import SimpleNamespace

import psycopg2
import pytest

from simulator.alert_event_manager import AlertEventManager
from ingestion import kafka_alerts_to_postgresql as loader


def make_event():
    manager = AlertEventManager(simulator_run_id="RUN-001")

    events = manager.process(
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

    return events[0]


def make_message(event=None, value=None, key=b"CONT001"):
    if value is None and event is not None:
        value = json.dumps(event).encode("utf-8")

    return SimpleNamespace(
        topic="container_alert_events",
        partition=0,
        offset=5,
        key=key,
        value=value,
        timestamp=1796644800000,
    )


class FakeCursor:
    def __init__(self, fetchone_values=None, fetchall_rows=None):
        self.fetchone_values = list(fetchone_values or [])
        self.fetchall_rows = list(fetchall_rows or [])
        self.executed = []

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def execute(self, sql, params=None):
        self.executed.append((sql, params))

    def fetchone(self):
        if not self.fetchone_values:
            return None

        return self.fetchone_values.pop(0)

    def fetchall(self):
        return self.fetchall_rows


class FakeConnection:
    def __init__(self, cursor):
        self._cursor = cursor
        self.commit_calls = 0
        self.rollback_calls = 0
        self.closed = False

    def cursor(self):
        return self._cursor

    def commit(self):
        self.commit_calls += 1

    def rollback(self):
        self.rollback_calls += 1

    def close(self):
        self.closed = True


class FakeConsumer:
    def __init__(self, records):
        self.records = records
        self.poll_calls = 0
        self.closed = False
        self.commits = []

    def poll(self, timeout_ms, max_records):
        self.poll_calls += 1

        if self.poll_calls == 1:
            return self.records

        return {}

    def commit(self, offsets):
        self.commits.append(offsets)

    def close(self, autocommit=False):
        self.closed = True


def test_valid_alert_event_passes_validation():
    event = make_event()

    assert loader.validate_alert_event(event) is None


def test_non_dictionary_alert_is_rejected():
    with pytest.raises(TypeError, match="JSON object"):
        loader.validate_alert_event(["invalid"])


def test_missing_required_alert_field_is_rejected():
    event = make_event()
    event.pop("episode_id")

    with pytest.raises(ValueError, match="episode_id"):
        loader.validate_alert_event(event)


def test_unsupported_parameter_is_rejected():
    event = make_event()
    event["parameter"] = "vibration_g"

    with pytest.raises(ValueError, match="parameter"):
        loader.validate_alert_event(event)


def test_recovered_alert_requires_recovery_timestamp():
    event = make_event()
    event["status"] = "RECOVERED"
    event["recovered_at"] = None

    with pytest.raises(ValueError, match="recovered_at"):
        loader.validate_alert_event(event)


def test_invalid_event_payload_identity_is_rejected():
    event = make_event()
    event["event_payload"]["episode_id"] = "WRONG"

    with pytest.raises(ValueError, match="episode_id"):
        loader.validate_alert_event(event)


def test_valid_kafka_alert_message_is_decoded():
    event = make_event()
    message = make_message(event)

    decoded, reason = loader.decode_alert_message(message)

    assert reason is None
    assert decoded["alert_event_id"] == event["alert_event_id"]


def test_malformed_json_is_rejected():
    message = make_message(value=b"{invalid-json")

    event, reason = loader.decode_alert_message(message)

    assert event is None
    assert reason == "Invalid JSON"


def test_tombstone_message_is_rejected():
    message = make_message(value=None)

    event, reason = loader.decode_alert_message(message)

    assert event is None
    assert "no payload" in reason


def test_kafka_key_must_match_container_id():
    message = make_message(
        event=make_event(),
        key=b"CONT999",
    )

    event, reason = loader.decode_alert_message(message)

    assert event is None
    assert "does not match" in reason


def test_database_insert_commits_successful_alert():
    event = make_event()

    cursor = FakeCursor(
        fetchone_values=[
            (event["alert_event_id"],)
        ]
    )

    conn = FakeConnection(cursor)
    message = make_message(event)

    inserted = loader.insert_alert_event(
        conn,
        event,
        message,
    )

    assert inserted is True
    assert conn.commit_calls == 1
    assert conn.rollback_calls == 0

    sql, params = cursor.executed[0]

    assert "raw.raw_container_alert_events" in sql
    assert params[0] == event["alert_event_id"]
    assert params[-3:] == (
        message.topic,
        message.partition,
        message.offset,
    )


def test_identical_replay_is_ignored():
    event = make_event()
    message = make_message(event)

    cursor = FakeCursor(
        fetchone_values=[None],
        fetchall_rows=[
            (
                event["alert_event_id"],
                event,
                message.topic,
                message.partition,
                message.offset,
            )
        ],
    )

    conn = FakeConnection(cursor)

    inserted = loader.insert_alert_event(
        conn,
        event,
        message,
    )

    assert inserted is False
    assert conn.commit_calls == 1
    assert conn.rollback_calls == 0
    assert len(cursor.executed) == 2


def test_conflicting_alert_event_is_not_silently_ignored():
    event = make_event()
    message = make_message(event)

    conflicting_payload = dict(event)
    conflicting_payload["severity"] = "CRITICAL"

    cursor = FakeCursor(
        fetchone_values=[None],
        fetchall_rows=[
            (
                event["alert_event_id"],
                conflicting_payload,
                message.topic,
                message.partition,
                message.offset,
            )
        ],
    )

    conn = FakeConnection(cursor)

    with pytest.raises(ValueError, match="Conflicting alert"):
        loader.insert_alert_event(
            conn,
            event,
            message,
        )

    assert conn.rollback_calls == 1
    assert conn.commit_calls == 0


def test_postgresql_connection_requires_restricted_loader():
    config = {
        "POSTGRES_HOST": "localhost",
        "POSTGRES_PORT": "5432",
        "POSTGRES_DATABASE": "postgres",
        "POSTGRES_USER": "admin",
        "POSTGRES_PASSWORD": "not-used",
        "POSTGRES_SSLMODE": "require",
    }

    with pytest.raises(ValueError, match="restricted"):
        loader.connect_postgresql(config=config)


def test_database_insert_precedes_kafka_offset_commit(monkeypatch):
    event = make_event()
    message = make_message(event)

    consumer = FakeConsumer({
        (message.topic, 0): [
            message
        ]
    })

    order = []

    monkeypatch.setattr(
        loader,
        "decode_alert_message",
        lambda message: (event, None),
    )

    def fake_insert(event, message):
        order.append("postgresql_committed")
        return True

    def fake_offset_commit(consumer, message):
        order.append("kafka_offset_committed")

    monkeypatch.setattr(
        loader,
        "insert_with_retry",
        fake_insert,
    )

    monkeypatch.setattr(
        loader,
        "commit_message_offset",
        fake_offset_commit,
    )

    result = loader.run_consumer(
        max_messages=1,
        idle_timeout=0,
        consumer_factory=lambda **kwargs: consumer,
    )

    assert order == [
        "postgresql_committed",
        "kafka_offset_committed",
    ]

    assert result["inserted"] == 1
    assert consumer.closed is True


def test_database_failure_prevents_offset_commit(monkeypatch):
    event = make_event()
    message = make_message(event)

    consumer = FakeConsumer({
        (message.topic, 0): [
            message
        ]
    })

    monkeypatch.setattr(
        loader,
        "decode_alert_message",
        lambda message: (event, None),
    )

    def failed_insert(event, message):
        raise RuntimeError("PostgreSQL unavailable")

    monkeypatch.setattr(
        loader,
        "insert_with_retry",
        failed_insert,
    )

    commit_calls = []

    monkeypatch.setattr(
        loader,
        "commit_message_offset",
        lambda consumer, message: commit_calls.append(True),
    )

    with pytest.raises(RuntimeError, match="PostgreSQL unavailable"):
        loader.run_consumer(
            max_messages=1,
            consumer_factory=lambda **kwargs: consumer,
        )

    assert commit_calls == []
    assert consumer.closed is True


def test_rejected_message_is_quarantined_before_offset_commit(
    monkeypatch,
):
    message = make_message(value=b"{bad}")

    consumer = FakeConsumer({
        (message.topic, 0): [
            message
        ]
    })

    order = []

    monkeypatch.setattr(
        loader,
        "decode_alert_message",
        lambda message: (None, "Invalid JSON"),
    )

    monkeypatch.setattr(
        loader,
        "quarantine_message",
        lambda message, reason: order.append("quarantined"),
    )

    monkeypatch.setattr(
        loader,
        "commit_message_offset",
        lambda consumer, message: order.append("offset_committed"),
    )

    result = loader.run_consumer(
        max_messages=1,
        idle_timeout=0,
        consumer_factory=lambda **kwargs: consumer,
    )

    assert order == [
        "quarantined",
        "offset_committed",
    ]

    assert result["rejected"] == 1


def test_dry_run_does_not_insert_or_commit(monkeypatch):
    event = make_event()
    message = make_message(event)

    consumer = FakeConsumer({
        (message.topic, 0): [
            message
        ]
    })

    monkeypatch.setattr(
        loader,
        "decode_alert_message",
        lambda message: (event, None),
    )

    monkeypatch.setattr(
        loader,
        "insert_with_retry",
        lambda event, message: pytest.fail(
            "Database insertion should not run in dry-run mode"
        ),
    )

    monkeypatch.setattr(
        loader,
        "commit_message_offset",
        lambda consumer, message: pytest.fail(
            "Kafka offset should not commit during dry-run"
        ),
    )

    result = loader.run_consumer(
        max_messages=1,
        idle_timeout=0,
        dry_run=True,
        consumer_factory=lambda **kwargs: consumer,
    )

    assert result["valid"] == 1
    assert result["inserted"] == 0


def test_duplicate_replay_is_counted_without_new_insert(monkeypatch):
    event = make_event()
    message = make_message(event)

    consumer = FakeConsumer({
        (message.topic, 0): [
            message
        ]
    })

    monkeypatch.setattr(
        loader,
        "decode_alert_message",
        lambda message: (event, None),
    )

    monkeypatch.setattr(
        loader,
        "insert_with_retry",
        lambda event, message: False,
    )

    monkeypatch.setattr(
        loader,
        "commit_message_offset",
        lambda consumer, message: None,
    )

    result = loader.run_consumer(
        max_messages=1,
        idle_timeout=0,
        consumer_factory=lambda **kwargs: consumer,
    )

    assert result["duplicates"] == 1
    assert result["inserted"] == 0
