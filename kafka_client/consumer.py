
import base64
import json
import os
import time
from pathlib import Path

from simulator.data_validator import validate_event
from kafka import KafkaConsumer, TopicPartition, OffsetAndMetadata
from kafka.errors import KafkaError

from kafka_client.kafka_config import (
    BOOTSTRAP_SERVERS,
    TELEMETRY_TOPIC,
    CONSUMER_GROUP_ID,
    AUTO_OFFSET_RESET,
    ENABLE_AUTO_COMMIT,
    CONSUMER_RECONNECT_BACKOFF_MS,
    CONSUMER_RECONNECT_BACKOFF_MAX_MS,
)


# Rejected Kafka records are preserved here as JSON Lines.
# Original keys and values are stored using Base64 encoding.
REJECTED_MESSAGES_FILE = (
    Path(__file__).resolve().parents[1]
    / "logs"
    / "rejected_kafka_messages.jsonl"
)


def create_consumer(
    group_id=CONSUMER_GROUP_ID,
    auto_offset_reset=AUTO_OFFSET_RESET,
    topic=TELEMETRY_TOPIC,
):
    if not isinstance(topic, str) or not topic.strip():
        raise ValueError("Kafka topic must be a non-empty string")

    return KafkaConsumer(
        topic,
        bootstrap_servers=BOOTSTRAP_SERVERS,
        group_id=group_id,
        auto_offset_reset=auto_offset_reset,
        enable_auto_commit=ENABLE_AUTO_COMMIT,
        reconnect_backoff_ms=CONSUMER_RECONNECT_BACKOFF_MS,
        reconnect_backoff_max_ms=CONSUMER_RECONNECT_BACKOFF_MAX_MS,
    )


def _base64_or_none(value, field_name):
    """Encode original Kafka bytes without losing information."""

    if value is None:
        return None

    if not isinstance(value, (bytes, bytearray, memoryview)):
        raise TypeError(
            f"Kafka message {field_name} must be bytes or None"
        )

    return base64.b64encode(bytes(value)).decode("ascii")


def quarantine_message(message, reason):
    """
    Durably preserve a rejected Kafka message before its offset is committed.

    The original key and value are stored as Base64 so invalid UTF-8,
    binary payloads and tombstone records can be investigated later.
    """

    record = {
        "reason": str(reason),
        "topic": message.topic,
        "partition": message.partition,
        "offset": message.offset,
        "kafka_timestamp": getattr(message, "timestamp", None),
        "timestamp_type": getattr(message, "timestamp_type", None),
        "key_base64": _base64_or_none(
            message.key,
            "key",
        ),
        "value_base64": _base64_or_none(
            message.value,
            "value",
        ),
        "tombstone": message.value is None,
    }

    rejected_file = Path(REJECTED_MESSAGES_FILE)
    rejected_file.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    serialized_record = json.dumps(
        record,
        ensure_ascii=False,
        separators=(",", ":"),
    )

    # Flush and synchronize the record before allowing its Kafka
    # offset to be committed.
    with rejected_file.open(
        "a",
        encoding="utf-8",
        newline="\n",
    ) as output:
        output.write(serialized_record + "\n")
        output.flush()
        os.fsync(output.fileno())


def commit_message_offset(
    consumer,
    message,
    max_retries=5,
    backoff_seconds=1.0,
    max_backoff_seconds=30.0,
):
    """Commit the next offset, retrying transient Kafka errors."""

    if max_retries < 0:
        raise ValueError("max_retries cannot be negative")

    if backoff_seconds <= 0 or max_backoff_seconds <= 0:
        raise ValueError("Backoff values must be positive")

    partition = TopicPartition(message.topic, message.partition)

    offset_data = {
        partition: OffsetAndMetadata(message.offset + 1, "", -1)
    }

    for attempt in range(max_retries + 1):
        try:
            consumer.commit(offset_data)
            return

        except KafkaError as error:
            if not getattr(error, "retriable", False):
                raise

            if attempt >= max_retries:
                raise

            delay = min(
                backoff_seconds * (2 ** attempt),
                max_backoff_seconds,
            )

            print(
                f"Offset commit failed: {error}. "
                f"Retrying in {delay:.1f} seconds."
            )

            time.sleep(delay)


def _quarantine_and_commit(
    consumer,
    message,
    reason,
    rejection_label="Rejected malformed message",
):
    """Quarantine a message successfully before committing its offset."""

    print(
        f"{rejection_label} at offset {message.offset}"
    )
    print(f"Reason: {reason}")

    quarantine_message(message, reason)

    # This is deliberately after the quarantine write.
    commit_message_offset(consumer, message)


def consume_messages(
    max_messages=None,
    group_id=CONSUMER_GROUP_ID,
    auto_offset_reset=AUTO_OFFSET_RESET,
    max_reconnect_attempts=5,
    reconnect_backoff_seconds=1.0,
    max_reconnect_backoff_seconds=30.0,
    poll_timeout_ms=1000,
    topic=TELEMETRY_TOPIC,
):

    if not isinstance(topic, str) or not topic.strip():
        raise ValueError("Kafka topic must be a non-empty string")

    if max_messages is not None and max_messages <= 0:
        raise ValueError("max_messages must be greater than zero")

    if max_reconnect_attempts < 0:
        raise ValueError("max_reconnect_attempts cannot be negative")

    if reconnect_backoff_seconds <= 0:
        raise ValueError("reconnect_backoff_seconds must be positive")

    if max_reconnect_backoff_seconds <= 0:
        raise ValueError("max_reconnect_backoff_seconds must be positive")

    if poll_timeout_ms <= 0:
        raise ValueError("poll_timeout_ms must be positive")

    received = 0
    processed = 0
    rejected = 0
    reconnect_attempt = 0
    consumer = None
    stop_requested = False

    print(f"Listening to topic: {topic}")
    print(f"Consumer group: {group_id}")
    print("Press CTRL+C to stop.\n")

    try:
        while not stop_requested:
            try:
                if consumer is None:
                    consumer = create_consumer(
                        group_id,
                        auto_offset_reset,
                        topic=topic,
                    )

                records = consumer.poll(
                    timeout_ms=poll_timeout_ms
                )

                reconnect_attempt = 0

            except KafkaError as error:
                if not getattr(error, "retriable", False):
                    print(f"Non-retriable Kafka error: {error}")
                    break

                reconnect_attempt += 1

                if reconnect_attempt > max_reconnect_attempts:
                    print(
                        "Kafka retry limit reached after "
                        f"{max_reconnect_attempts} retries: {error}"
                    )
                    break

                delay = min(
                    reconnect_backoff_seconds
                    * (2 ** (reconnect_attempt - 1)),
                    max_reconnect_backoff_seconds,
                )

                print(
                    f"Transient Kafka error: {error}\n"
                    f"Retrying poll in {delay:.1f} seconds "
                    f"(attempt {reconnect_attempt}/"
                    f"{max_reconnect_attempts})."
                )

                # Retain the consumer so kafka-python can manage
                # its internal broker reconnection.
                time.sleep(delay)
                continue

            # Process available records.
            for partition_messages in records.values():
                for message in partition_messages:
                    received += 1

                    # Kafka tombstones have no value payload.
                    # Preserve them rather than attempting to decode None.
                    if message.value is None:
                        _quarantine_and_commit(
                            consumer,
                            message,
                            "Kafka tombstone message has no value payload",
                            rejection_label="Rejected tombstone message",
                        )
                        rejected += 1

                    else:
                        try:
                            if message.key is None:
                                key = None
                            elif isinstance(
                                message.key,
                                (bytes, bytearray, memoryview),
                            ):
                                key = bytes(message.key).decode("utf-8")
                            else:
                                raise TypeError(
                                    "Kafka message key must be bytes or None"
                                )

                            if not isinstance(
                                message.value,
                                (bytes, bytearray, memoryview),
                            ):
                                raise TypeError(
                                    "Kafka message value must be bytes"
                                )

                            raw_value = bytes(message.value).decode("utf-8")
                            value = json.loads(raw_value)

                        except UnicodeDecodeError as error:
                            _quarantine_and_commit(
                                consumer,
                                message,
                                f"Invalid UTF-8 encoding: {error}",
                            )
                            rejected += 1

                        except json.JSONDecodeError as error:
                            _quarantine_and_commit(
                                consumer,
                                message,
                                f"Invalid JSON: {error}",
                            )
                            rejected += 1

                        except TypeError as error:
                            _quarantine_and_commit(
                                consumer,
                                message,
                                f"Malformed Kafka message: {error}",
                            )
                            rejected += 1

                        else:
                            is_valid, validation_message = validate_event(
                                value
                            )

                            if not is_valid:
                                _quarantine_and_commit(
                                    consumer,
                                    message,
                                    validation_message,
                                    rejection_label=(
                                        "Rejected invalid telemetry message"
                                    ),
                                )
                                rejected += 1

                            else:
                                print("Received valid telemetry message:")
                                print("Key:", key)
                                print(
                                    "Value:",
                                    json.dumps(value, indent=4),
                                )

                                # Commit only after successful processing.
                                commit_message_offset(consumer, message)
                                processed += 1

                    if (
                        max_messages is not None
                        and received >= max_messages
                    ):
                        print(
                            "\nConfigured consumer message limit reached."
                        )
                        stop_requested = True
                        break

                if stop_requested:
                    break

    except KafkaError as error:
        print(
            "Consumer stopped after Kafka "
            f"processing/commit failure: {error}"
        )

    except KeyboardInterrupt:
        print("\nConsumer stopped by user.")

    except Exception as error:
        print(f"Unexpected consumer error: {error}")

    finally:
        if consumer is not None:
            try:
                consumer.close(autocommit=False)
                print("Consumer connection closed.")
            except KafkaError as error:
                print(f"Warning while closing consumer: {error}")

        print("\nConsumer Summary")
        print(f"Messages received: {received}")
        print(f"Messages processed: {processed}")
        print(f"Messages rejected: {rejected}")


if __name__ == "__main__":
    consume_messages()
