
"""AtmoSync Kafka alert-event consumer for Supabase PostgreSQL.

Consumes container_alert_events, validates alert contracts, quarantines
invalid records, and persists valid alert events in PostgreSQL.

Reliability order:
    1. Validate Kafka event.
    2. Insert or verify duplicate in PostgreSQL.
    3. Commit PostgreSQL transaction.
    4. Commit Kafka offset.

A Kafka offset is never committed before the corresponding database
operation succeeds.
"""

import argparse
import base64
import json
import logging
import math
import os
import sys
import time

from collections.abc import Mapping
from pathlib import Path
from datetime import datetime

import psycopg2
from dotenv import dotenv_values
from kafka import KafkaConsumer
from kafka.errors import KafkaError
from kafka.structs import TopicPartition, OffsetAndMetadata

from kafka_client.kafka_config import (
    ALERT_TOPIC,
    BOOTSTRAP_SERVERS,
)


REPO_ROOT = Path(__file__).resolve().parents[1]

CONFIG_FILE = REPO_ROOT / ".env.postgres.loader"

CONFIG = dotenv_values(
    CONFIG_FILE,
    interpolate=False,
)

REJECTED_FILE = (
    REPO_ROOT / "logs" / "rejected_alert_messages.jsonl"
)

DEFAULT_GROUP_ID = "atmosync_postgresql_alert_loader"

BATCH_SIZE = 1
POLL_TIMEOUT_MS = 5000
MAX_DATABASE_RETRIES = 3
MAX_OFFSET_COMMIT_RETRIES = 5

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

ALLOWED_PARAMETERS = {
    "temperature_c",
    "humidity_pct",
    "sensor_freshness",
}

REQUIRED_TEXT_FIELDS = (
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

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)

log = logging.getLogger("postgresql_alert_loader")


def reject_json_constant(value):
    """Reject non-standard JSON values such as NaN and Infinity."""
    raise ValueError(f"Invalid JSON constant: {value}")


def contains_null_character(value):
    """Detect null characters unsupported by PostgreSQL JSONB."""
    if isinstance(value, str):
        return "\x00" in value

    if isinstance(value, Mapping):
        return any(
            contains_null_character(key)
            or contains_null_character(item)
            for key, item in value.items()
        )

    if isinstance(value, (list, tuple)):
        return any(
            contains_null_character(item)
            for item in value
        )

    return False


def normalize_timestamp(value, field_name):
    """Validate a timezone-aware ISO 8601 timestamp."""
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
            f"{field_name} is not a valid ISO 8601 timestamp"
        ) from exc

    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(
            f"{field_name} must include a timezone"
        )

    return parsed


def validate_alert_event(event):
    """Validate one standardized AtmoSync alert event.

    Returns None for valid events.
    Raises ValueError or TypeError for invalid records.
    """
    if not isinstance(event, dict):
        raise TypeError("Alert event must be a JSON object")

    for field in REQUIRED_TEXT_FIELDS:
        value = event.get(field)

        if not isinstance(value, str) or not value.strip():
            raise ValueError(
                f"Missing or invalid required field: {field}"
            )

    if event["parameter"] not in ALLOWED_PARAMETERS:
        raise ValueError("Unsupported alert parameter")

    if event["status"] not in ALLOWED_STATUSES:
        raise ValueError("Unsupported alert status")

    if event["severity"] not in ALLOWED_SEVERITIES:
        raise ValueError("Unsupported alert severity")

    if not isinstance(event.get("notification_required"), bool):
        raise ValueError(
            "notification_required must be a boolean"
        )

    normalize_timestamp(event["event_ts"], "event_ts")

    for field in (
        "first_seen_at",
        "last_seen_at",
        "recovered_at",
    ):
        value = event.get(field)

        if value is not None:
            normalize_timestamp(value, field)

    if (
        event["status"] == "RECOVERED"
        and event.get("recovered_at") is None
    ):
        raise ValueError(
            "RECOVERED events must contain recovered_at"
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

    payload = event.get("event_payload")

    if not isinstance(payload, Mapping):
        raise ValueError(
            "event_payload must be a JSON object"
        )

    if (
        payload.get("alert_event_id")
        != event["alert_event_id"]
    ):
        raise ValueError(
            "event_payload alert_event_id does not match"
        )

    if (
        payload.get("episode_id")
        != event["episode_id"]
    ):
        raise ValueError(
            "event_payload episode_id does not match"
        )

    try:
        json.dumps(
            event,
            ensure_ascii=False,
            allow_nan=False,
        )

        if contains_null_character(event):
            raise ValueError("Unsupported null character")

    except (TypeError, OverflowError) as exc:
        raise ValueError(
            "Alert event is not JSON serializable"
        ) from exc

    return None


def encode_bytes(value):
    """Preserve raw Kafka bytes using Base64."""
    if value is None:
        return None

    if not isinstance(value, (bytes, bytearray, memoryview)):
        raise TypeError("Kafka payload must contain bytes")

    return base64.b64encode(
        bytes(value)
    ).decode("ascii")


def quarantine_message(message, reason):
    """Durably preserve a rejected Kafka message before offset commit."""
    record = {
        "reason": str(reason),
        "topic": message.topic,
        "partition": message.partition,
        "offset": message.offset,
        "kafka_timestamp": getattr(
            message,
            "timestamp",
            None,
        ),
        "key_base64": encode_bytes(message.key),
        "value_base64": encode_bytes(message.value),
        "tombstone": message.value is None,
    }

    REJECTED_FILE.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    serialized = json.dumps(
        record,
        ensure_ascii=False,
        separators=(",", ":"),
    )

    with REJECTED_FILE.open(
        "a",
        encoding="utf-8",
        newline="\n",
    ) as output:
        output.write(serialized + "\n")
        output.flush()
        os.fsync(output.fileno())


def connect_postgresql(config=None):
    """Connect using the restricted PostgreSQL loader account."""
    settings = CONFIG if config is None else config

    required_fields = (
        "POSTGRES_HOST",
        "POSTGRES_PORT",
        "POSTGRES_DATABASE",
        "POSTGRES_USER",
        "POSTGRES_PASSWORD",
    )

    missing = [
        field
        for field in required_fields
        if not settings.get(field)
    ]

    if missing:
        raise ValueError(
            "Missing PostgreSQL loader configuration: "
            + ", ".join(missing)
        )

    user = settings["POSTGRES_USER"]

    if user.split(".", 1)[0] != "atmosync_loader_svc":
        raise ValueError(
            "Only the restricted atmosync_loader_svc account is permitted"
        )

    sslmode = settings.get("POSTGRES_SSLMODE", "require")

    if sslmode not in ("require", "verify-ca", "verify-full"):
        raise ValueError(
            "A secure PostgreSQL SSL mode is required"
        )

    return psycopg2.connect(
        host=settings["POSTGRES_HOST"],
        port=int(settings["POSTGRES_PORT"]),
        dbname=settings["POSTGRES_DATABASE"],
        user=user,
        password=settings["POSTGRES_PASSWORD"],
        sslmode=sslmode,
        connect_timeout=15,
    )


def check_connection():
    """Verify restricted database connection and alert-table access."""
    conn = connect_postgresql()

    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT current_user, current_database()"
            )

            user, database = cur.fetchone()

            if user.split(".", 1)[0] != "atmosync_loader_svc":
                raise RuntimeError(
                    "Connected using an unexpected database account"
                )

            cur.execute("""
                SELECT COUNT(*)
                FROM raw.raw_container_alert_events
            """)

            alert_count = cur.fetchone()[0]

            log.info("Connected as: %s", user)
            log.info("Database: %s", database)
            log.info("Existing alert events: %s", alert_count)

    finally:
        conn.close()


def decode_alert_message(message):
    """Decode and validate one Kafka alert message."""
    if message.value is None:
        return None, "Kafka tombstone has no payload"

    try:
        if message.key is not None:
            key = bytes(message.key).decode("utf-8")
        else:
            key = None

        raw_value = bytes(message.value).decode("utf-8")

        event = json.loads(
            raw_value,
            parse_constant=reject_json_constant,
        )

    except UnicodeDecodeError:
        return None, "Invalid UTF-8"

    except (json.JSONDecodeError, ValueError, RecursionError):
        return None, "Invalid JSON"

    except TypeError:
        return None, "Malformed Kafka key or value"

    try:
        validate_alert_event(event)

        if contains_null_character(event):
            return None, "Unsupported null character"

        if key is not None:
            if (
                not isinstance(event, dict)
                or key.strip().upper()
                != event["container_id"].strip().upper()
            ):
                return None, "Kafka key does not match container_id"

    except (TypeError, ValueError) as exc:
        return None, str(exc)

    try:
        payload = json.dumps(
            event,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        )

        payload.encode("utf-8")

    except (TypeError, ValueError, UnicodeError, RecursionError):
        return None, "Invalid JSONB payload"

    return event, None


INSERT_ALERT_SQL = """
    INSERT INTO raw.raw_container_alert_events (
        alert_event_id,
        episode_id,
        source_event_id,
        container_id,
        parameter,
        alert_type,
        status,
        severity,
        condition,
        event_ts,
        first_seen_at,
        last_seen_at,
        recovered_at,
        observed_value,
        recommended_min,
        recommended_max,
        notification_required,
        recovery_reason,
        interruption_reason,
        simulator_run_id,
        event_payload,
        kafka_topic,
        kafka_partition,
        kafka_offset
    )
    VALUES (
        %s, %s, %s, %s, %s, %s, %s, %s, %s,
        %s, %s, %s, %s, %s, %s, %s, %s, %s,
        %s, %s, %s::jsonb, %s, %s, %s
    )
    ON CONFLICT DO NOTHING
    RETURNING alert_event_id
"""


def insert_alert_event(conn, event, message):
    """Persist one alert and safely recognize an identical replay.

    Returns True when newly inserted and False for an identical duplicate.
    Conflicting records never get silently discarded.
    """
    payload_json = json.dumps(
        dict(event),
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
    )

    payload_object = dict(event)

    values = (
        event["alert_event_id"],
        event["episode_id"],
        event.get("source_event_id"),
        event["container_id"],
        event["parameter"],
        event["alert_type"],
        event["status"],
        event["severity"],
        event.get("condition"),
        event["event_ts"],
        event.get("first_seen_at"),
        event.get("last_seen_at"),
        event.get("recovered_at"),
        event.get("observed_value"),
        event.get("recommended_min"),
        event.get("recommended_max"),
        event["notification_required"],
        event.get("recovery_reason"),
        event.get("interruption_reason"),
        event["simulator_run_id"],
        payload_json,
        message.topic,
        message.partition,
        message.offset,
    )

    try:
        with conn.cursor() as cur:
            cur.execute(INSERT_ALERT_SQL, values)

            inserted = cur.fetchone()

            if inserted is not None:
                conn.commit()
                return True

            # A uniqueness conflict occurred. Verify that it is an
            # identical replay rather than a conflicting alert record.
            cur.execute(
                """
                SELECT
                    alert_event_id,
                    event_payload,
                    kafka_topic,
                    kafka_partition,
                    kafka_offset
                FROM raw.raw_container_alert_events
                WHERE alert_event_id = %s
                   OR (
                       kafka_topic = %s
                       AND kafka_partition = %s
                       AND kafka_offset = %s
                   )
                """,
                (
                    event["alert_event_id"],
                    message.topic,
                    message.partition,
                    message.offset,
                ),
            )

            existing_rows = cur.fetchall()

            if len(existing_rows) != 1:
                raise RuntimeError(
                    "Conflicting alert uniqueness records detected"
                )

            (
                existing_event_id,
                existing_payload,
                existing_topic,
                existing_partition,
                existing_offset,
            ) = existing_rows[0]

            same_payload = existing_payload == payload_object

            same_event_id = (
                existing_event_id == event["alert_event_id"]
            )

            same_kafka_position = (
                existing_topic == message.topic
                and existing_partition == message.partition
                and existing_offset == message.offset
            )

            if (
                same_payload
                and (same_event_id or same_kafka_position)
            ):
                conn.commit()
                return False

            raise ValueError(
                "Conflicting alert event ID or Kafka position"
            )

    except Exception:
        conn.rollback()
        raise


def insert_with_retry(event, message):
    """Persist an alert, retrying transient connection failures."""
    for attempt in range(1, MAX_DATABASE_RETRIES + 1):
        conn = None

        try:
            conn = connect_postgresql()

            return insert_alert_event(
                conn,
                event,
                message,
            )

        except (
            psycopg2.OperationalError,
            psycopg2.InterfaceError,
        ) as exc:
            log.warning(
                "PostgreSQL failure: attempt %s/%s (%s)",
                attempt,
                MAX_DATABASE_RETRIES,
                type(exc).__name__,
            )

            if attempt >= MAX_DATABASE_RETRIES:
                raise

        finally:
            if conn is not None:
                conn.close()

        time.sleep(2 ** attempt)

    raise RuntimeError("PostgreSQL retry loop ended unexpectedly")


def commit_message_offset(
    consumer,
    message,
    max_retries=MAX_OFFSET_COMMIT_RETRIES,
):
    """Commit the next Kafka offset after successful handling."""
    if max_retries < 0:
        raise ValueError("max_retries cannot be negative")

    partition = TopicPartition(
        message.topic,
        message.partition,
    )

    offsets = {
        partition: OffsetAndMetadata(
            message.offset + 1,
            "",
            -1,
        )
    }

    for attempt in range(max_retries + 1):
        try:
            consumer.commit(offsets=offsets)
            return

        except KafkaError as exc:
            if (
                not getattr(exc, "retriable", False)
                or attempt >= max_retries
            ):
                raise

            delay = min(
                0.5 * (2 ** attempt),
                10.0,
            )

            log.warning(
                "Kafka offset commit failed; retrying in %.1f seconds",
                delay,
            )

            time.sleep(delay)


def create_alert_consumer(
    bootstrap_servers=BOOTSTRAP_SERVERS,
    topic=ALERT_TOPIC,
    group_id=DEFAULT_GROUP_ID,
):
    """Create an alert consumer with automatic commits disabled."""
    if not isinstance(topic, str) or not topic.strip():
        raise ValueError("Kafka alert topic must be non-empty")

    if not isinstance(group_id, str) or not group_id.strip():
        raise ValueError("Consumer group ID must be non-empty")

    return KafkaConsumer(
        topic,
        bootstrap_servers=bootstrap_servers,
        group_id=group_id,
        enable_auto_commit=False,
        auto_offset_reset="earliest",
        max_poll_records=BATCH_SIZE,
        max_poll_interval_ms=300000,
        allow_auto_create_topics=False,
    )


def run_consumer(
    bootstrap_servers=BOOTSTRAP_SERVERS,
    topic=ALERT_TOPIC,
    group_id=DEFAULT_GROUP_ID,
    dry_run=False,
    max_messages=None,
    idle_timeout=30,
    consumer_factory=None,
):
    """Consume alert events and persist them before committing offsets."""
    if max_messages is not None and max_messages <= 0:
        raise ValueError("max_messages must be positive")

    if idle_timeout < 0:
        raise ValueError("idle_timeout cannot be negative")

    factory = consumer_factory or create_alert_consumer

    consumer = factory(
        bootstrap_servers=bootstrap_servers,
        topic=topic,
        group_id=group_id,
    )

    totals = {
        "received": 0,
        "valid": 0,
        "rejected": 0,
        "inserted": 0,
        "duplicates": 0,
    }

    last_activity = time.monotonic()

    log.info("Alert Kafka topic: %s", topic)
    log.info("Consumer group: %s", group_id)
    log.info("Dry run: %s", dry_run)

    try:
        while True:
            if (
                max_messages is not None
                and totals["received"] >= max_messages
            ):
                break

            records = consumer.poll(
                timeout_ms=POLL_TIMEOUT_MS,
                max_records=BATCH_SIZE,
            )

            if not records:
                if (
                    idle_timeout > 0
                    and time.monotonic() - last_activity
                    >= idle_timeout
                ):
                    break

                continue

            for partition_messages in records.values():
                for message in partition_messages:
                    totals["received"] += 1
                    last_activity = time.monotonic()

                    event, reason = decode_alert_message(message)

                    if reason is not None:
                        totals["rejected"] += 1

                        log.warning(
                            "Rejected alert message at offset %s: %s",
                            message.offset,
                            reason,
                        )

                        if not dry_run:
                            # Quarantine must succeed before the offset
                            # can be acknowledged.
                            quarantine_message(message, reason)
                            commit_message_offset(
                                consumer,
                                message,
                            )

                    else:
                        totals["valid"] += 1

                        if not dry_run:
                            newly_inserted = insert_with_retry(
                                event,
                                message,
                            )

                            # The PostgreSQL transaction has committed
                            # before this Kafka offset commit is attempted.
                            commit_message_offset(
                                consumer,
                                message,
                            )

                            if newly_inserted:
                                totals["inserted"] += 1
                            else:
                                totals["duplicates"] += 1

                    if (
                        max_messages is not None
                        and totals["received"] >= max_messages
                    ):
                        break

                if (
                    max_messages is not None
                    and totals["received"] >= max_messages
                ):
                    break

    finally:
        consumer.close(autocommit=False)

        log.info("Alert consumer closed")
        log.info("Final totals: %s", totals)

    return totals


def main():
    parser = argparse.ArgumentParser(
        description="AtmoSync Kafka alert-to-PostgreSQL loader"
    )

    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify PostgreSQL alert-table access",
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate Kafka alert events without inserting or committing",
    )

    parser.add_argument(
        "--bootstrap-servers",
        default=BOOTSTRAP_SERVERS,
    )

    parser.add_argument(
        "--topic",
        default=ALERT_TOPIC,
    )

    parser.add_argument(
        "--group-id",
        default=DEFAULT_GROUP_ID,
    )

    parser.add_argument(
        "--max-messages",
        type=int,
        default=None,
    )

    parser.add_argument(
        "--idle-timeout",
        type=int,
        default=30,
    )

    args = parser.parse_args()

    if args.check:
        check_connection()
        return 0

    if args.max_messages is not None and args.max_messages <= 0:
        parser.error("--max-messages must be positive")

    if args.idle_timeout < 0:
        parser.error("--idle-timeout cannot be negative")

    run_consumer(
        bootstrap_servers=args.bootstrap_servers,
        topic=args.topic,
        group_id=args.group_id,
        dry_run=args.dry_run,
        max_messages=args.max_messages,
        idle_timeout=args.idle_timeout,
    )

    return 0


if __name__ == "__main__":
    sys.exit(main())
