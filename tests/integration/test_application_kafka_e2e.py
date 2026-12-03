
import os
import time
import uuid

import pytest
from kafka import KafkaConsumer as OffsetReader, TopicPartition
from kafka.admin import KafkaAdminClient, NewTopic

import kafka_client.consumer as consumer_module

from kafka_client.kafka_config import BOOTSTRAP_SERVERS
from kafka_client.producer import TelemetryProducer

from simulator.container_generator import create_containers
from simulator.event_builder import build_sensor_event, event_to_dict
from simulator.data_validator import validate_event
from simulator.simulation_metadata import (
    load_product_references_for_containers,
)


def test_application_producer_to_consumer_e2e(
    monkeypatch,
    capsys,
):
    """
    Verify product-aware telemetry through the actual application
    producer, Kafka broker and application consumer.

    Run explicitly with ATMOSYNC_RUN_KAFKA_E2E=1.
    """

    if os.environ.get("ATMOSYNC_RUN_KAFKA_E2E") != "1":
        pytest.skip(
            "Set ATMOSYNC_RUN_KAFKA_E2E=1 to run the live Kafka test"
        )

    suffix = uuid.uuid4().hex[:10]

    topic = f"atmosync_day26_e2e_{suffix}"
    group_id = f"atmosync-day26-e2e-{suffix}"

    admin = KafkaAdminClient(
        bootstrap_servers=BOOTSTRAP_SERVERS,
        client_id=f"atmosync-day26-admin-{suffix}",
    )

    topic_created = False
    producer = None
    offset_reader = None

    try:
        # Create an isolated single-partition review topic.
        admin.create_topics(
            new_topics=[
                NewTopic(
                    name=topic,
                    num_partitions=1,
                    replication_factor=1,
                )
            ]
        )

        topic_created = True

        # Load the same canonical product references used by the simulator.
        containers = create_containers()

        product_references = load_product_references_for_containers(
            containers
        )

        assert containers, "No simulator containers were configured"

        assert all(
            container_id in product_references
            for container_id in containers
        ), "Every test container must have a product reference"

        expected_events = []
        published_metadata = []

        # Generate and publish two events per container.
        producer = TelemetryProducer(topic=topic)

        for container_id in containers:
            for _ in range(2):
                event = build_sensor_event(
                    container_id,
                    product_reference=product_references[container_id],
                )

                event_data = event_to_dict(event)

                is_valid, validation_message = validate_event(event_data)

                assert is_valid, validation_message

                metadata = producer.send_event(event_data)

                expected_events.append(event_data)
                published_metadata.append(metadata)

                assert metadata.topic == topic
                assert metadata.partition == 0

        producer.close()
        producer = None

        expected_count = len(expected_events)

        assert expected_count == len(containers) * 2

        published_offsets = [
            metadata.offset
            for metadata in published_metadata
        ]

        assert published_offsets == list(range(expected_count))

        # Capture events while retaining the real application validator.
        consumed_events = []

        original_validator = consumer_module.validate_event

        def capture_validated_event(event):
            result = original_validator(event)

            if result[0]:
                consumed_events.append(event)

            return result

        monkeypatch.setattr(
            consumer_module,
            "validate_event",
            capture_validated_event,
        )

        # Consume using the actual application consumer.
        consumer_module.consume_messages(
            max_messages=expected_count,
            group_id=group_id,
            auto_offset_reset="earliest",
            max_reconnect_attempts=2,
            reconnect_backoff_seconds=0.5,
            max_reconnect_backoff_seconds=2.0,
            poll_timeout_ms=500,
            topic=topic,
        )

        consumer_output = capsys.readouterr().out

        assert f"Messages received: {expected_count}" in consumer_output
        assert f"Messages processed: {expected_count}" in consumer_output
        assert "Messages rejected: 0" in consumer_output

        # Verify that the original event IDs survived Kafka transport.
        expected_ids = [
            event["event_id"]
            for event in expected_events
        ]

        consumed_ids = [
            event["event_id"]
            for event in consumed_events
        ]

        assert consumed_ids == expected_ids

        # Verify that the complete telemetry payloads match.
        assert consumed_events == expected_events

        # Verify the application's committed Kafka group offset.
        offset_reader = OffsetReader(
            bootstrap_servers=BOOTSTRAP_SERVERS,
            group_id=group_id,
            enable_auto_commit=False,
        )

        partition = TopicPartition(topic, 0)

        committed_offset = offset_reader.committed(partition)

        assert committed_offset == expected_count

        print("\nDAY 26 APPLICATION E2E RESULTS")
        print(f"Review topic: {topic}")
        print(f"Consumer group: {group_id}")
        print(f"Events published: {expected_count}")
        print(f"Events consumed: {len(consumed_events)}")
        print(f"Events rejected: 0")
        print(f"Published offsets: {published_offsets}")
        print(f"Committed offset: {committed_offset}")
        print("Event ID reconciliation: PASSED")
        print("Full payload reconciliation: PASSED")

    finally:
        if producer is not None:
            producer.close()

        if offset_reader is not None:
            offset_reader.close()

        if topic_created:
            try:
                admin.delete_topics([topic])
            except Exception as error:
                print(f"Warning: temporary topic cleanup failed: {error}")

        admin.close()
