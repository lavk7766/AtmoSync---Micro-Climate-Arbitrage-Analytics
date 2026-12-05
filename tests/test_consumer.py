import base64
import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from kafka import OffsetAndMetadata, TopicPartition
from kafka.errors import KafkaConnectionError, KafkaError

import kafka_client.consumer as consumer_module


def create_test_message(offset, value, key=b"CONT001"):
    return SimpleNamespace(
        topic="container_sensor_telemetry",
        partition=0,
        offset=offset,
        key=key,
        value=value,
    )
def create_valid_telemetry_payload(event_id, container_id):
    return json.dumps({
        "event_id": event_id,
        "container_id": container_id,
        "timestamp": "2026-11-30T10:00:00Z",
        "temperature_c": 3.5,
        "humidity_pct": 92.0,
        "vibration_g": 0.2,
        "latitude": 28.6139,
        "longitude": 77.2090,
        "source_type": "synthetic_simulated",
    }).encode("utf-8")

def create_batch(messages):
    partition = TopicPartition(
        "container_sensor_telemetry", 0
    )
    return {partition: messages}


def create_mock_consumer(batches):
    consumer = MagicMock()
    consumer.poll.side_effect = batches
    return consumer
def test_create_consumer_uses_custom_topic(monkeypatch):
    custom_topic = "atmosync_test_delayed_events"

    captured = {}
    fake_consumer = MagicMock()

    def fake_kafka_consumer(*args, **kwargs):
        captured["args"] = args
        captured["kwargs"] = kwargs
        return fake_consumer

    monkeypatch.setattr(
        consumer_module,
        "KafkaConsumer",
        fake_kafka_consumer,
    )

    result = consumer_module.create_consumer(
        group_id="delayed-event-test-group",
        auto_offset_reset="earliest",
        topic=custom_topic,
    )

    assert result is fake_consumer
    assert captured["args"] == (custom_topic,)
    assert captured["kwargs"]["group_id"] == "delayed-event-test-group"
    assert captured["kwargs"]["auto_offset_reset"] == "earliest"


def test_consume_messages_uses_custom_topic(
    monkeypatch, capsys
):
    custom_topic = "atmosync_test_delayed_events"

    message = create_test_message(
        10,
        create_valid_telemetry_payload("delayed-001", "CONT001"),
    )
    message.topic = custom_topic

    mock_consumer = create_mock_consumer([
        create_batch([message])
    ])

    factory = MagicMock(return_value=mock_consumer)

    monkeypatch.setattr(
        consumer_module,
        "create_consumer",
        factory,
    )

    consumer_module.consume_messages(
        max_messages=1,
        group_id="delayed-event-test-group",
        topic=custom_topic,
    )

    factory.assert_called_once_with(
        "delayed-event-test-group",
        consumer_module.AUTO_OFFSET_RESET,
        topic=custom_topic,
    )

    expected_partition = TopicPartition(custom_topic, 0)

    mock_consumer.commit.assert_called_once_with({
        expected_partition: OffsetAndMetadata(11, "", -1)
    })

    output = capsys.readouterr().out

    assert f"Listening to topic: {custom_topic}" in output
    assert "Messages processed: 1" in output


def test_valid_message_is_processed_and_committed(
    monkeypatch, capsys
):
    message = create_test_message(
        100,
        create_valid_telemetry_payload("test-001", "CONT001")
    )

    mock_consumer = create_mock_consumer([
        create_batch([message])
    ])

    monkeypatch.setattr(
        consumer_module,
        "create_consumer",
        lambda *args, **kwargs: mock_consumer,
    )

    consumer_module.consume_messages(
        max_messages=1,
        group_id="test-group",
        auto_offset_reset="latest",
    )

    expected_partition = TopicPartition(
        "container_sensor_telemetry", 0
    )

    expected_offset = OffsetAndMetadata(101, "", -1)

    mock_consumer.commit.assert_called_once_with({
        expected_partition: expected_offset
    })

    mock_consumer.close.assert_called_once_with(
        autocommit=False
    )

    output = capsys.readouterr().out

    assert "Messages received: 1" in output
    assert "Messages processed: 1" in output
    assert "Messages rejected: 0" in output


def test_malformed_json_is_rejected_without_stopping(
    monkeypatch, capsys,tmp_path
):
    messages = [
        create_test_message(200, b"{invalid json"),
        create_test_message(
            201,
            create_valid_telemetry_payload("test-002", "CONT002")
        ),
    ]
    rejected_file = tmp_path / "rejected.jsonl"
    monkeypatch.setattr(
        consumer_module,
        "REJECTED_MESSAGES_FILE",
        rejected_file,
    )

    mock_consumer = create_mock_consumer([
        create_batch(messages)
    ])

    monkeypatch.setattr(
        consumer_module,
        "create_consumer",
        lambda *args, **kwargs: mock_consumer,
    )

    consumer_module.consume_messages(
        max_messages=2,
        group_id="test-group",
        auto_offset_reset="latest",
    )

    assert mock_consumer.commit.call_count == 2

    committed_offsets = [
        call.args[0]
        for call in mock_consumer.commit.call_args_list
    ]

    actual_offsets = [
        next(iter(offset_map.values())).offset
        for offset_map in committed_offsets
    ]

    assert actual_offsets == [201, 202]

    mock_consumer.close.assert_called_once_with(
        autocommit=False
    )

    output = capsys.readouterr().out

    assert "Rejected malformed message" in output
    assert "Messages received: 2" in output
    assert "Messages processed: 1" in output
    assert "Messages rejected: 1" in output


def test_consumer_rejects_invalid_message_limit(monkeypatch):
    factory = MagicMock()

    monkeypatch.setattr(
        consumer_module,
        "create_consumer",
        factory,
    )

    with pytest.raises(ValueError):
        consumer_module.consume_messages(max_messages=0)

    factory.assert_not_called()


def test_consumer_stops_at_message_limit(
    monkeypatch, capsys
):
    messages = [
    create_test_message(
        offset,
        create_valid_telemetry_payload(
            f"test-{offset}",
            "CONT001",
        ),
    )
    for offset in range(300, 305)
]

    mock_consumer = create_mock_consumer([
        create_batch(messages)
    ])

    monkeypatch.setattr(
        consumer_module,
        "create_consumer",
        lambda *args, **kwargs: mock_consumer,
    )

    consumer_module.consume_messages(
        max_messages=2,
        group_id="test-group",
        auto_offset_reset="latest",
    )

    assert mock_consumer.commit.call_count == 2

    output = capsys.readouterr().out

    assert "Messages received: 2" in output
    assert "Messages processed: 2" in output


def test_consumer_retries_after_temporary_connection_failure(
    monkeypatch, capsys
):
    message = create_test_message(
        400,
        create_valid_telemetry_payload("retry-001", "CONT001")
    )

    mock_consumer = create_mock_consumer([
        KafkaConnectionError("Temporary broker failure"),
        create_batch([message]),
    ])

    factory = MagicMock(return_value=mock_consumer)

    monkeypatch.setattr(
        consumer_module,
        "create_consumer",
        factory,
    )

    sleep = MagicMock()
    monkeypatch.setattr(
        consumer_module.time,
        "sleep",
        sleep,
    )

    consumer_module.consume_messages(
        max_messages=1,
        group_id="recovery-test",
        max_reconnect_attempts=2,
        reconnect_backoff_seconds=1,
    )

    # The same consumer object is retained.
    factory.assert_called_once()

    sleep.assert_called_once_with(1.0)

    mock_consumer.commit.assert_called_once()

    mock_consumer.close.assert_called_once_with(
        autocommit=False
    )

    output = capsys.readouterr().out

    assert "Transient Kafka error" in output
    assert "Messages processed: 1" in output


def test_consumer_stops_after_retry_limit(
    monkeypatch, capsys
):
    errors = [
        KafkaConnectionError("Broker unavailable"),
        KafkaConnectionError("Broker unavailable"),
        KafkaConnectionError("Broker unavailable"),
    ]

    mock_consumer = create_mock_consumer(errors)

    factory = MagicMock(return_value=mock_consumer)

    monkeypatch.setattr(
        consumer_module,
        "create_consumer",
        factory,
    )

    sleep = MagicMock()
    monkeypatch.setattr(
        consumer_module.time,
        "sleep",
        sleep,
    )

    consumer_module.consume_messages(
        group_id="retry-limit-test",
        max_reconnect_attempts=2,
        reconnect_backoff_seconds=1,
        max_reconnect_backoff_seconds=5,
    )

    factory.assert_called_once()

    assert mock_consumer.poll.call_count == 3

    delays = [
        call.args[0]
        for call in sleep.call_args_list
    ]

    assert delays == [1.0, 2.0]

    mock_consumer.close.assert_called_once_with(
        autocommit=False
    )

    output = capsys.readouterr().out

    assert "Kafka retry limit reached" in output


def test_consumer_does_not_retry_non_retriable_error(
    monkeypatch, capsys
):
    mock_consumer = create_mock_consumer([
        KafkaError("Non-retriable Kafka failure")
    ])

    factory = MagicMock(return_value=mock_consumer)

    monkeypatch.setattr(
        consumer_module,
        "create_consumer",
        factory,
    )

    sleep = MagicMock()
    monkeypatch.setattr(
        consumer_module.time,
        "sleep",
        sleep,
    )

    consumer_module.consume_messages(
        group_id="non-retriable-test",
        max_reconnect_attempts=5,
    )

    factory.assert_called_once()
    mock_consumer.poll.assert_called_once()
    sleep.assert_not_called()

    mock_consumer.close.assert_called_once_with(
        autocommit=False
    )

    output = capsys.readouterr().out

    assert "Non-retriable Kafka error" in output


def test_consumer_rejects_invalid_reconnect_settings():
    with pytest.raises(ValueError):
        consumer_module.consume_messages(
            max_reconnect_attempts=-1
        )

    with pytest.raises(ValueError):
        consumer_module.consume_messages(
            reconnect_backoff_seconds=0
        )

    with pytest.raises(ValueError):
        consumer_module.consume_messages(
            poll_timeout_ms=0
        )

def test_offset_commit_retries_after_connection_failure(
    monkeypatch
):
    message = create_test_message(
        500,
        b'{"event_id": "commit-retry", "container_id": "CONT001"}'
    )

    consumer = MagicMock()

    consumer.commit.side_effect = [
        KafkaConnectionError("Temporary broker failure"),
        None,
    ]

    sleep = MagicMock()
    monkeypatch.setattr(
        consumer_module.time,
        "sleep",
        sleep,
    )

    consumer_module.commit_message_offset(
        consumer,
        message,
    )

    assert consumer.commit.call_count == 2
    sleep.assert_called_once_with(1.0)


def test_offset_commit_does_not_retry_permanent_error(
    monkeypatch
):
    message = create_test_message(
        501,
        b'{"event_id": "commit-failure", "container_id": "CONT001"}'
    )

    consumer = MagicMock()
    consumer.commit.side_effect = KafkaError(
        "Permanent commit failure"
    )

    sleep = MagicMock()
    monkeypatch.setattr(
        consumer_module.time,
        "sleep",
        sleep,
    )

    with pytest.raises(KafkaError):
        consumer_module.commit_message_offset(
            consumer,
            message,
        )

    consumer.commit.assert_called_once()
    sleep.assert_not_called()
def test_invalid_telemetry_json_is_rejected_and_committed(
    monkeypatch, capsys,tmp_path
):
    event = {
        "event_id": "invalid-001",
        "container_id": "CONT001",
        "timestamp": "2026-11-30T10:00:00Z",
        "temperature_c": "cold",
        "humidity_pct": 90.0,
        "vibration_g": 0.2,
        "latitude": 28.6139,
        "longitude": 77.2090,
        "source_type": "synthetic_simulated",
    }

    message = create_test_message(
        600,
        json.dumps(event).encode("utf-8"),
    )
    rejected_file = tmp_path / "rejected.jsonl"
    monkeypatch.setattr(
        consumer_module,
        "REJECTED_MESSAGES_FILE",
        rejected_file,
    )

    mock_consumer = create_mock_consumer([
        create_batch([message])
    ])

    monkeypatch.setattr(
        consumer_module,
        "create_consumer",
        lambda *args, **kwargs: mock_consumer,
    )

    consumer_module.consume_messages(
        max_messages=1,
        group_id="invalid-telemetry-test",
    )

    mock_consumer.commit.assert_called_once()

    output = capsys.readouterr().out

    assert "Rejected invalid telemetry message" in output
    assert "temperature_c must be numeric" in output
    assert "Messages processed: 0" in output
    assert "Messages rejected: 1" in output
def test_invalid_utf8_message_is_quarantined_with_original_bytes(
    monkeypatch, capsys, tmp_path
):
    rejected_file = tmp_path / "rejected.jsonl"

    monkeypatch.setattr(
        consumer_module,
        "REJECTED_MESSAGES_FILE",
        rejected_file,
    )

    original_payload = b"\xff\xfe\x80invalid-utf8"

    message = create_test_message(
        700,
        original_payload,
    )
    message.timestamp = 1790000000000

    mock_consumer = create_mock_consumer([
        create_batch([message])
    ])

    monkeypatch.setattr(
        consumer_module,
        "create_consumer",
        lambda *args, **kwargs: mock_consumer,
    )

    consumer_module.consume_messages(
        max_messages=1,
        group_id="invalid-utf8-test",
    )

    records = [
        json.loads(line)
        for line in rejected_file.read_text(
            encoding="utf-8"
        ).splitlines()
    ]

    assert len(records) == 1

    record = records[0]

    assert record["topic"] == message.topic
    assert record["partition"] == message.partition
    assert record["offset"] == message.offset
    assert record["kafka_timestamp"] == message.timestamp

    assert base64.b64decode(
        record["key_base64"]
    ) == message.key

    assert base64.b64decode(
        record["value_base64"]
    ) == original_payload

    assert "UTF-8" in record["reason"]

    mock_consumer.commit.assert_called_once()

    output = capsys.readouterr().out

    assert "Messages rejected: 1" in output
    assert "Messages processed: 0" in output


def test_tombstone_message_is_quarantined_before_commit(
    monkeypatch, capsys, tmp_path
):
    rejected_file = tmp_path / "rejected.jsonl"

    monkeypatch.setattr(
        consumer_module,
        "REJECTED_MESSAGES_FILE",
        rejected_file,
    )

    message = create_test_message(
        701,
        None,
    )

    mock_consumer = create_mock_consumer([
        create_batch([message])
    ])

    # The quarantine record must exist before the offset is committed.
    def verify_quarantine_before_commit(offsets):
        assert rejected_file.exists()

    mock_consumer.commit.side_effect = (
        verify_quarantine_before_commit
    )

    monkeypatch.setattr(
        consumer_module,
        "create_consumer",
        lambda *args, **kwargs: mock_consumer,
    )

    consumer_module.consume_messages(
        max_messages=1,
        group_id="tombstone-test",
    )

    records = [
        json.loads(line)
        for line in rejected_file.read_text(
            encoding="utf-8"
        ).splitlines()
    ]

    assert len(records) == 1

    record = records[0]

    assert record["offset"] == 701
    assert record["value_base64"] is None
    assert record["tombstone"] is True

    assert mock_consumer.commit.call_count == 1

    output = capsys.readouterr().out

    assert "Messages rejected: 1" in output
    assert "Messages processed: 0" in output


def test_quarantine_failure_prevents_offset_commit(
    monkeypatch, capsys
):
    message = create_test_message(
        702,
        None,
    )

    mock_consumer = create_mock_consumer([
        create_batch([message])
    ])

    def fail_quarantine(*args, **kwargs):
        raise OSError("Simulated disk write failure")

    monkeypatch.setattr(
        consumer_module,
        "create_consumer",
        lambda *args, **kwargs: mock_consumer,
    )

    monkeypatch.setattr(
        consumer_module,
        "quarantine_message",
        fail_quarantine,
    )

    consumer_module.consume_messages(
        max_messages=1,
        group_id="quarantine-failure-test",
    )

    mock_consumer.commit.assert_not_called()

    mock_consumer.close.assert_called_once_with(
        autocommit=False
    )

    output = capsys.readouterr().out

    assert "Simulated disk write failure" in output


def test_quarantine_preserves_none_key(
    monkeypatch, tmp_path
):
    rejected_file = tmp_path / "rejected.jsonl"

    monkeypatch.setattr(
        consumer_module,
        "REJECTED_MESSAGES_FILE",
        rejected_file,
    )

    message = create_test_message(
        703,
        b"\xffinvalid",
        key=None,
    )

    consumer_module.quarantine_message(
        message,
        "Invalid UTF-8 in Kafka message",
    )

    record = json.loads(
        rejected_file.read_text(encoding="utf-8")
    )

    assert record["key_base64"] is None
    assert base64.b64decode(
        record["value_base64"]
    ) == b"\xffinvalid"