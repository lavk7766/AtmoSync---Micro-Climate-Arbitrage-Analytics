import base64
import tempfile
from pathlib import Path
from kafka.structs import TopicPartition
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch, MagicMock

import psycopg2
import ingestion.kafka_to_postgresql as loader


class TestPostgreSQLLoader(unittest.TestCase):

    def setUp(self):
        self.event = {
            "event_id": "TEST_001",
            "container_id": "CONT001",
            "timestamp": "2026-12-05T05:30:00Z",
            "temperature_c": 3.5,
            "humidity_pct": 85.0,
            "vibration_g": 0.02,
            "latitude": 19.9975,
            "longitude": 73.7898,
            "source_type": "synthetic_test"
        }

    def make_message(self, value):
        return SimpleNamespace(
            topic="test_topic",
            partition=0,
            offset=101,
            key=b"CONT001",
            value=value
        )

    def test_valid_event(self):
        self.assertIsNone(loader.validate(self.event))

    def test_invalid_humidity(self):
        self.event["humidity_pct"] = 150
        self.assertIsNotNone(loader.validate(self.event))

    def test_invalid_latitude(self):
        self.event["latitude"] = 95
        self.assertIsNotNone(loader.validate(self.event))

    def test_invalid_longitude(self):
        self.event["longitude"] = 200
        self.assertIsNotNone(loader.validate(self.event))

    def test_missing_temperature(self):
        del self.event["temperature_c"]
        self.assertIsNotNone(loader.validate(self.event))

    def test_invalid_timestamp(self):
        self.event["timestamp"] = "invalid"
        self.assertIsNotNone(loader.validate(self.event))

    def test_nan_temperature(self):
        self.event["temperature_c"] = float("nan")
        self.assertIsNotNone(loader.validate(self.event))

    def test_boolean_temperature(self):
        self.event["temperature_c"] = True
        self.assertIsNotNone(loader.validate(self.event))

    def test_valid_message(self):
        message = self.make_message(
            json.dumps(self.event).encode("utf-8")
        )

        row, reason = loader.process_message(message)

        self.assertIsNone(reason)
        self.assertEqual(json.loads(row[0]), self.event)
        self.assertEqual(row[1:], ("test_topic", 0, 101))

    def test_invalid_json(self):
        row, reason = loader.process_message(
            self.make_message(b"{invalid}")
        )

        self.assertIsNone(row)
        self.assertIsNotNone(reason)

    def test_invalid_utf8(self):
        row, reason = loader.process_message(
            self.make_message(b"\xff\xfe")
        )

        self.assertIsNone(row)
        self.assertIsNotNone(reason)

    def test_tombstone(self):
        row, reason = loader.process_message(
            self.make_message(None)
        )

        self.assertIsNone(row)
        self.assertIsNotNone(reason)

    def test_actual_null_character(self):
        self.assertTrue(
            loader.contains_null_character("CONT\x00")
        )

    def test_literal_escaped_text(self):
        self.assertFalse(
            loader.contains_null_character(r"\u0000")
        )

    def test_nested_null_character(self):
        self.assertTrue(
            loader.contains_null_character(
                {"data": ["ABC\x00"]}
            )
        )

    def test_empty_batch(self):
        conn = MagicMock()

        self.assertEqual(loader.insert_batch(conn, []), 0)
        conn.cursor.assert_not_called()
        conn.commit.assert_not_called()

    @patch.object(loader, "execute_values")
    def test_successful_insert(self, mock_execute):
        conn = MagicMock()
        mock_execute.return_value = [(101,)]

        rows = [
            (json.dumps(self.event), "test_topic", 0, 101)
        ]

        self.assertEqual(loader.insert_batch(conn, rows), 1)
        conn.commit.assert_called_once()
        conn.rollback.assert_not_called()

    @patch.object(loader, "execute_values")
    def test_insert_failure(self, mock_execute):
        conn = MagicMock()
        mock_execute.side_effect = psycopg2.OperationalError(
            "Simulated database failure"
        )

        rows = [
            (json.dumps(self.event), "test_topic", 0, 101)
        ]

        with self.assertRaises(psycopg2.OperationalError):
            loader.insert_batch(conn, rows)

        conn.rollback.assert_called_once()
        conn.commit.assert_not_called()

    @patch.object(loader, "execute_values")
    def test_rollback_failure(self, mock_execute):
        conn = MagicMock()

        mock_execute.side_effect = psycopg2.OperationalError(
            "Original database failure"
        )

        conn.rollback.side_effect = psycopg2.InterfaceError(
            "Connection closed"
        )

        rows = [
            (json.dumps(self.event), "test_topic", 0, 101)
        ]

        with self.assertRaisesRegex(
            psycopg2.OperationalError,
            "Original database failure"
        ):
            loader.insert_batch(conn, rows)

        conn.commit.assert_not_called()



    def test_literal_escape_message(self):
        self.event["note"] = r"\u0000"

        message = self.make_message(
            json.dumps(self.event).encode("utf-8")
        )

        row, reason = loader.process_message(message)

        self.assertIsNone(reason)
        self.assertIsNotNone(row)

    def test_actual_null_message(self):
        self.event["note"] = "ABC\x00"

        message = self.make_message(
            json.dumps(self.event).encode("utf-8")
        )

        row, reason = loader.process_message(message)

        self.assertIsNone(row)
        self.assertIsNotNone(reason)

    def test_quarantine_preserves_payload(self):
        message = self.make_message(b"\xff\xfe")

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "rejected.jsonl"

            with patch.object(loader, "REJECTED_FILE", path):
                loader.quarantine_message(
                    message, "Invalid UTF-8"
                )

            record = json.loads(
                path.read_text(encoding="utf-8")
            )

            self.assertEqual(record["offset"], 101)
            self.assertEqual(record["topic"], "test_topic")
            self.assertEqual(
                base64.b64decode(record["value_base64"]),
                b"\xff\xfe"
            )

    def test_quarantine_disk_failure(self):
        message = self.make_message(b"invalid")

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "rejected.jsonl"

            with patch.object(loader, "REJECTED_FILE", path):
                with patch.object(
                    loader.os,
                    "fsync",
                    side_effect=OSError("Disk failure")
                ):
                    with self.assertRaises(OSError):
                        loader.quarantine_message(
                            message, "Invalid JSON"
                        )

    def test_retry_success(self):
        conn1 = MagicMock()
        conn2 = MagicMock()

        rows = [
            (json.dumps(self.event), "test_topic", 0, 101)
        ]

        with patch.object(
            loader,
            "connect_postgresql",
            side_effect=[conn1, conn2]
        ) as connect:

            with patch.object(
                loader,
                "insert_batch",
                side_effect=[
                    psycopg2.OperationalError("Temporary failure"),
                    1
                ]
            ):
                with patch.object(loader.time, "sleep") as sleep:
                    self.assertEqual(
                        loader.insert_with_retry(rows), 1
                    )

        self.assertEqual(connect.call_count, 2)
        sleep.assert_called_once_with(2)
        conn1.close.assert_called_once()
        conn2.close.assert_called_once()

    def test_retry_exhausted(self):
        rows = [
            (json.dumps(self.event), "test_topic", 0, 101)
        ]

        with patch.object(
            loader,
            "connect_postgresql",
            side_effect=psycopg2.OperationalError(
                "Database unavailable"
            )
        ) as connect:

            with patch.object(loader.time, "sleep"):
                with self.assertRaises(psycopg2.OperationalError):
                    loader.insert_with_retry(rows)

        self.assertEqual(
            connect.call_count,
            loader.MAX_RETRIES
        )

    def test_batch_commit_order(self):
        consumer = MagicMock()
        operations = []

        partition = TopicPartition("test_topic", 0)

        valid = self.make_message(
            json.dumps(self.event).encode("utf-8")
        )

        invalid = self.make_message(b"{invalid}")
        invalid.offset = 102

        records = {partition: [valid, invalid]}

        def insert(rows):
            operations.append("insert")
            return 1

        def quarantine(message, reason):
            operations.append("quarantine")

        def commit(**kwargs):
            operations.append("commit")

        consumer.commit.side_effect = commit

        with patch.object(
            loader, "insert_with_retry", side_effect=insert
        ):
            with patch.object(
                loader,
                "quarantine_message",
                side_effect=quarantine
            ):
                result = loader.process_batch(
                    consumer, records
                )

        self.assertEqual(
            operations,
            ["quarantine", "insert", "commit"]
        )

        self.assertEqual(result["received"], 2)
        self.assertEqual(result["inserted"], 1)
        self.assertEqual(result["rejected"], 1)

        offsets = consumer.commit.call_args.kwargs["offsets"]

        self.assertEqual(offsets[partition].offset, 103)

    def test_database_failure_prevents_commit(self):
        consumer = MagicMock()

        partition = TopicPartition("test_topic", 0)

        message = self.make_message(
            json.dumps(self.event).encode("utf-8")
        )

        with patch.object(
            loader,
            "insert_with_retry",
            side_effect=psycopg2.OperationalError(
                "Database failure"
            )
        ):
            with self.assertRaises(psycopg2.OperationalError):
                loader.process_batch(
                    consumer, {partition: [message]}
                )

        consumer.commit.assert_not_called()

    def test_quarantine_failure_prevents_commit(self):
        consumer = MagicMock()

        partition = TopicPartition("test_topic", 0)
        message = self.make_message(b"{invalid}")

        with patch.object(
            loader,
            "quarantine_message",
            side_effect=OSError("Disk failure")
        ):
            with self.assertRaises(OSError):
                loader.process_batch(
                    consumer, {partition: [message]}
                )

        consumer.commit.assert_not_called()

    def test_dry_run_no_writes(self):
        consumer = MagicMock()
        partition = TopicPartition("test_topic", 0)

        valid = self.make_message(
            json.dumps(self.event).encode("utf-8")
        )

        invalid = self.make_message(b"{invalid}")
        invalid.offset = 102

        with patch.object(loader, "insert_with_retry") as insert:
            with patch.object(loader, "quarantine_message") as quarantine:

                result = loader.process_batch(
                    consumer,
                    {partition: [valid, invalid]},
                    dry_run=True
                )

                insert.assert_not_called()
                quarantine.assert_not_called()

        consumer.commit.assert_not_called()
        self.assertEqual(result["received"], 2)
        self.assertEqual(result["valid"], 1)
        self.assertEqual(result["rejected"], 1)
        self.assertEqual(result["inserted"], 0)
        # --------------------------------------------------
    # Additional reliability and edge-case tests
    # --------------------------------------------------

    def test_multiple_partitions(self):
        consumer = MagicMock()

        partition0 = TopicPartition("test_topic", 0)
        partition1 = TopicPartition("test_topic", 1)

        payload = json.dumps(self.event).encode("utf-8")

        message1 = self.make_message(payload)
        message1.offset = 101

        message2 = self.make_message(payload)
        message2.partition = 1
        message2.offset = 205

        records = {
            partition0: [message1],
            partition1: [message2]
        }

        with patch.object(
            loader, "insert_with_retry", return_value=2
        ):
            result = loader.process_batch(consumer, records)

        consumer.commit.assert_called_once()

        offsets = consumer.commit.call_args.kwargs["offsets"]

        self.assertEqual(offsets[partition0].offset, 102)
        self.assertEqual(offsets[partition1].offset, 206)
        self.assertEqual(result["inserted"], 2)

    def test_empty_poll_batch(self):
        consumer = MagicMock()

        with patch.object(loader, "insert_with_retry") as insert:
            with patch.object(loader, "quarantine_message") as quarantine:
                result = loader.process_batch(consumer, {})

                insert.assert_not_called()
                quarantine.assert_not_called()

        consumer.commit.assert_not_called()
        self.assertEqual(result["received"], 0)
        self.assertEqual(result["inserted"], 0)

    def test_kafka_commit_failure(self):
        consumer = MagicMock()

        consumer.commit.side_effect = RuntimeError(
            "Simulated Kafka commit failure"
        )

        partition = TopicPartition("test_topic", 0)

        message = self.make_message(
            json.dumps(self.event).encode("utf-8")
        )

        with patch.object(
            loader, "insert_with_retry", return_value=1
        ) as insert:

            with self.assertRaisesRegex(
                RuntimeError, "Simulated Kafka commit failure"
            ):
                loader.process_batch(
                    consumer, {partition: [message]}
                )

            insert.assert_called_once()

        consumer.commit.assert_called_once()

    def test_permanent_error_no_retry(self):
        conn = MagicMock()

        rows = [
            (json.dumps(self.event), "test_topic", 0, 101)
        ]

        with patch.object(
            loader, "connect_postgresql", return_value=conn
        ) as connect:

            with patch.object(
                loader,
                "insert_batch",
                side_effect=psycopg2.ProgrammingError(
                    "Invalid SQL"
                )
            ):
                with patch.object(loader.time, "sleep") as sleep:
                    with self.assertRaises(psycopg2.ProgrammingError):
                        loader.insert_with_retry(rows)

                    sleep.assert_not_called()

        connect.assert_called_once()
        conn.close.assert_called_once()
if __name__ == "__main__":
    unittest.main(verbosity=2)