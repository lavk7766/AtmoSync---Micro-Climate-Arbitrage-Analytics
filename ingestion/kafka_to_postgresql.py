"""
AtmoSync Kafka to PostgreSQL loader.

Receives Kafka telemetry, validates sensor readings,
quarantines rejected messages and stores valid events
in Supabase PostgreSQL.
"""

import argparse
import base64
import json
import logging
import math
import os
import sys
import time

from datetime import datetime
from pathlib import Path

import psycopg2
from psycopg2.extras import execute_values
from dotenv import dotenv_values
from kafka import KafkaConsumer
from kafka.structs import TopicPartition, OffsetAndMetadata


REPO_ROOT = Path(__file__).resolve().parents[1]

CONFIG = dotenv_values(
    REPO_ROOT / ".env.postgres.loader",
    interpolate=False
)

REJECTED_FILE = (
    REPO_ROOT / "logs" / "rejected_postgresql_events.jsonl"
)

BATCH_SIZE = 500
POLL_TIMEOUT_MS = 5000
MAX_RETRIES = 3

REQUIRED_TEXT_FIELDS = [
    "event_id",
    "container_id",
    "timestamp",
    "source_type"
]

REQUIRED_NUMERIC_FIELDS = [
    "temperature_c",
    "humidity_pct",
    "vibration_g"
]

GPS_SETTING = os.environ.get(
    "GPS_REQUIRED",
    CONFIG.get("GPS_REQUIRED") or "true"
).strip().lower()

if GPS_SETTING not in ("true", "false"):
    raise ValueError("GPS_REQUIRED must be true or false")

GPS_REQUIRED = GPS_SETTING == "true"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s"
)

log = logging.getLogger("postgresql_loader")

def validate(event):
    """Return None for valid events, otherwise an error reason."""

    if not isinstance(event, dict):
        return "event is not a JSON object"

    # Validate required text fields
    for field in REQUIRED_TEXT_FIELDS:
        value = event.get(field)

        if not isinstance(value, str) or not value.strip():
            return f"missing or empty field: {field}"

    # Validate timestamp and timezone
    try:
        parsed_ts = datetime.fromisoformat(
            event["timestamp"].replace("Z", "+00:00")
        )

        if parsed_ts.tzinfo is None or parsed_ts.utcoffset() is None:
            return "timestamp must include timezone"

    except ValueError:
        return "timestamp is not a valid ISO 8601 value"

    # Validate required numeric sensor fields
    for field in REQUIRED_NUMERIC_FIELDS:
        value = event.get(field)

        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return f"field is not numeric: {field}"

        try:
            if not math.isfinite(value):
                return f"field is not finite: {field}"
        except OverflowError:
            return f"field is too large: {field}"

    # Validate humidity range
    if not 0 <= event["humidity_pct"] <= 100:
        return "humidity_pct outside 0-100"

    # Validate GPS coordinates
    for name, low, high in (
        ("latitude", -90, 90),
        ("longitude", -180, 180),
    ):
        value = event.get(name)

        if value is None:
            if GPS_REQUIRED:
                return f"missing field: {name}"
            continue

        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return f"field is not numeric: {name}"

        if not low <= value <= high:
            return f"{name} outside {low} to {high}"

    return None

def encode_bytes(value):
    """Preserve original Kafka bytes using Base64."""

    if value is None:
        return None

    if not isinstance(value, (bytes, bytearray, memoryview)):
        raise TypeError("Kafka payload must contain bytes")

    return base64.b64encode(bytes(value)).decode("ascii")


def quarantine_message(message, reason):
    """Durably preserve rejected Kafka messages."""

    record = {
        "reason": str(reason),
        "topic": message.topic,
        "partition": message.partition,
        "offset": message.offset,
        "kafka_timestamp": getattr(message, "timestamp", None),
        "timestamp_type": getattr(message, "timestamp_type", None),
        "key_base64": encode_bytes(message.key),
        "value_base64": encode_bytes(message.value),
        "tombstone": message.value is None,
    }

    REJECTED_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with REJECTED_FILE.open(
        "a",
        encoding="utf-8",
        newline="\n"
    ) as output:

        output.write(
            json.dumps(record, ensure_ascii=True) + "\n"
        )

        output.flush()
        os.fsync(output.fileno())

    log.warning(
        "Quarantined message: topic=%s partition=%s offset=%s",
        message.topic,
        message.partition,
        message.offset
    )

def connect_postgresql():
    """Connect using dedicated loader credentials."""

    required_fields = [
        "POSTGRES_HOST",
        "POSTGRES_PORT",
        "POSTGRES_DATABASE",
        "POSTGRES_USER",
        "POSTGRES_PASSWORD"
    ]

    missing = [
        field for field in required_fields
        if not CONFIG.get(field)
    ]

    if missing:
        raise ValueError(
            "Missing loader configuration: "
            + ", ".join(missing)
        )

    if CONFIG["POSTGRES_USER"].split(".", 1)[0] != "atmosync_loader_svc":
        raise ValueError(
            "Only the restricted loader account is permitted"
        )

    sslmode = CONFIG.get("POSTGRES_SSLMODE", "require")

    if sslmode not in ("require", "verify-ca", "verify-full"):
        raise ValueError("Secure SSL mode is required")

    return psycopg2.connect(
        host=CONFIG["POSTGRES_HOST"],
        port=CONFIG["POSTGRES_PORT"],
        dbname=CONFIG["POSTGRES_DATABASE"],
        user=CONFIG["POSTGRES_USER"],
        password=CONFIG["POSTGRES_PASSWORD"],
        sslmode=sslmode,
        connect_timeout=15
    )

def check_connection():
    """Verify PostgreSQL connection and telemetry access."""

    conn = connect_postgresql()

    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT current_user, current_database()"
            )

            user, database = cur.fetchone()

            if user != "atmosync_loader_svc":
                raise RuntimeError(
                    "Unexpected PostgreSQL account"
                    )

            log.info("Connected as: %s", user)
            log.info("Database: %s", database)

            cur.execute("""
                SELECT COUNT(*)
                FROM raw.raw_container_telemetry
            """)

            log.info(
                "Existing telemetry records: %s",
                cur.fetchone()[0]
            )

    finally:
        conn.close()
        log.info("Connection closed")

def insert_batch(conn, rows):
    """Insert valid telemetry and skip duplicate Kafka positions."""

    if not rows:
        return 0

    sql = """
        INSERT INTO raw.raw_container_telemetry (
            event_payload,
            kafka_topic,
            kafka_partition,
            kafka_offset
        )
        VALUES %s
        ON CONFLICT (
            kafka_topic,
            kafka_partition,
            kafka_offset
        )
        DO NOTHING
        RETURNING kafka_offset
    """

    try:
        with conn.cursor() as cur:
            inserted_rows = execute_values(
                cur,
                sql,
                rows,
                template="(%s::jsonb, %s, %s, %s)",
                page_size=BATCH_SIZE,
                fetch=True
            )

        inserted_count = len(inserted_rows)

        conn.commit()

        return inserted_count

    except Exception:
        try:
            conn.rollback()
        except psycopg2.Error:
            log.warning(
                "Rollback unavailable; connection may be closed"
            )
        raise
def insert_with_retry(rows):
    """Retry temporary PostgreSQL connection failures."""

    if not rows:
        return 0

    for attempt in range(1, MAX_RETRIES + 1):

        conn = None

        try:
            conn = connect_postgresql()

            return insert_batch(conn, rows)

        except (
            psycopg2.OperationalError,
            psycopg2.InterfaceError
        ) as exc:

            log.warning(
                "Database connection failure: attempt %s/%s (%s)",
                attempt,
                MAX_RETRIES,
                type(exc).__name__
            )

            if attempt == MAX_RETRIES:
                log.error("Maximum database attempts reached")
                raise

        finally:
            if conn is not None:
                conn.close()

        time.sleep(2 ** attempt)
def reject_json_constant(value):
    """Reject non-standard JSON constants."""

    raise ValueError(f"Invalid JSON constant: {value}")
def contains_null_character(value):
    """Detect actual null characters in JSON keys and values."""

    if isinstance(value, str):
        return "\x00" in value

    if isinstance(value, dict):
        return any(
            contains_null_character(key)
            or contains_null_character(item)
            for key, item in value.items()
        )

    if isinstance(value, list):
        return any(
            contains_null_character(item)
            for item in value
        )

    return False

def process_message(message):
    """Decode and validate a Kafka message."""

    if message.value is None:
        return None, "Missing message payload"

    try:
        if message.key is not None:
            message.key.decode("utf-8")

        raw = message.value.decode("utf-8")

        event = json.loads(
            raw,
            parse_constant=reject_json_constant
        )

    except UnicodeDecodeError:
        return None, "Invalid UTF-8"

    except (ValueError, RecursionError):
        return None, "Invalid JSON"

    reason = validate(event)

    if reason is not None:
        return None, reason

    try:
        payload = json.dumps(
            event,
            ensure_ascii=False,
            allow_nan=False
        )

        payload.encode("utf-8")

        if contains_null_character(event):
            return None, "Unsupported null character"

    except (ValueError, UnicodeError, RecursionError):
        return None, "Invalid JSONB payload"

    row = (
        payload,
        message.topic,
        message.partition,
        message.offset
    )

    return row, None
def process_batch(consumer, records, dry_run=False):
    """Process a Kafka poll batch before committing offsets."""

    rows = []
    offsets = {}
    rejected = 0
    received = 0

    for partition, messages in records.items():

        for message in messages:

            received += 1

            row, reason = process_message(message)

            if reason is not None:

                rejected += 1

                if not dry_run:
                    quarantine_message(message, reason)

            else:
                rows.append(row)

            offsets[partition] = OffsetAndMetadata(
                message.offset + 1,
                "",
                -1
            )

    inserted = 0

    if not dry_run:

        if rows:
            inserted = insert_with_retry(rows)

        if offsets:
            consumer.commit(offsets=offsets)

    return {
        "received": received,
        "valid": len(rows),
        "rejected": rejected,
        "inserted": inserted,
        "not_newly_inserted": (
            len(rows) - inserted if not dry_run else 0
        )
    }
def run_consumer(
    bootstrap_servers,
    topic,
    group_id,
    dry_run=False,
    max_messages=None,
    idle_timeout=30
):
    """Consume Kafka telemetry and process it safely."""

    consumer = KafkaConsumer(
        topic,
        bootstrap_servers=bootstrap_servers,
        group_id=group_id,
        enable_auto_commit=False,
        auto_offset_reset="earliest",
        max_poll_records=BATCH_SIZE,
        max_poll_interval_ms=300000,
        allow_auto_create_topics=False
    )

    totals = {
        "received": 0,
        "valid": 0,
        "rejected": 0,
        "inserted": 0,
        "not_newly_inserted": 0
    }

    last_activity = time.monotonic()

    log.info("Kafka topic: %s", topic)
    log.info("Consumer group: %s", group_id)
    log.info("Dry run: %s", dry_run)

    try:
        while True:

            remaining = BATCH_SIZE

            if max_messages is not None:
                remaining = min(
                    BATCH_SIZE,
                    max_messages - totals["received"]
                )

                if remaining <= 0:
                    break

            records = consumer.poll(
                timeout_ms=POLL_TIMEOUT_MS,
                max_records=remaining
            )

            if not records:

                if (
                    idle_timeout > 0
                    and time.monotonic() - last_activity
                    >= idle_timeout
                ):
                    log.info("Idle timeout reached")
                    break

                continue

            result = process_batch(
                consumer,
                records,
                dry_run=dry_run
            )

            for key in totals:
                totals[key] += result[key]

            last_activity = time.monotonic()

            log.info("Batch results: %s", result)

    except KeyboardInterrupt:
        log.info("Consumer stopped by user")

    finally:
        consumer.close(autocommit=False)
        log.info("Kafka consumer closed")
        log.info("Final totals: %s", totals)

    return totals

def main():
    parser = argparse.ArgumentParser(
        description="AtmoSync PostgreSQL loader"
    )

    parser.add_argument(
        "--check",
        action="store_true",
        help="Test PostgreSQL connection"
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate without writing or committing"
    )

    parser.add_argument("--bootstrap-servers")
    parser.add_argument("--topic")
    parser.add_argument("--group-id")

    parser.add_argument(
        "--max-messages",
        type=int,
        default=None
    )

    parser.add_argument(
        "--idle-timeout",
        type=int,
        default=30
    )

    args = parser.parse_args()

    if args.check:
        check_connection()
        return 0

    if not all([
        args.bootstrap_servers,
        args.topic,
        args.group_id
    ]):
        parser.error(
            "--bootstrap-servers, --topic and "
            "--group-id are required for ingestion"
        )

    if (
        args.max_messages is not None
        and args.max_messages <= 0
    ):
        parser.error("--max-messages must be positive")

    if args.idle_timeout < 0:
        parser.error("--idle-timeout cannot be negative")

    run_consumer(
        bootstrap_servers=args.bootstrap_servers,
        topic=args.topic,
        group_id=args.group_id,
        dry_run=args.dry_run,
        max_messages=args.max_messages,
        idle_timeout=args.idle_timeout
    )

    return 0


if __name__ == "__main__":
    sys.exit(main())
