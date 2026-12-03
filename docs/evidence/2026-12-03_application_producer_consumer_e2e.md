
# Application-Level Kafka End-to-End Integration Evidence

**Project:** AtmoSync – Micro-Climate Arbitrage Analytics
**Date:** 3 December 2026
**Developer:** Aditya
**Branch:** Aditya-Singh-Bisht
**Test:** Python application producer-to-consumer integration

## 1. Objective

Verify that telemetry generated through the application's event builder can be published using the actual TelemetryProducer, received through the actual Kafka consumer implementation, validated, and committed successfully.

The test uses a dedicated Kafka topic and consumer group to avoid interfering with the main telemetry stream.

## 2. Test Environment

- Kafka broker: localhost:9092
- Docker container: atmosync-kafka
- Kafka image: apache/kafka:4.4.0
- Topic: atmosync_day26_e2e_95be0793f4
- Consumer group: atmosync-day26-e2e-95be0793f4
- Partitions: 1
- Replication factor: 1
- Consumer auto-commit: Disabled
- Offset reset: earliest

## 3. Application Components

The test used:

- `simulator.event_builder.build_sensor_event()`
- `simulator.event_builder.event_to_dict()`
- `simulator.data_validator.validate_event()`
- `kafka_client.producer.TelemetryProducer`
- `kafka_client.consumer.consume_messages()`
- The actual Kafka broker

Product references were loaded using the existing container-to-product mapping.

Two telemetry events were generated for each configured container.

## 4. Publishing Results

| Metric | Result |
|---|---:|
| Containers | 5 |
| Events generated | 10 |
| Events published | 10 |
| Partition | 0 |
| First offset | 0 |
| Last offset | 9 |

The producer waited for broker acknowledgements for each event.

## 5. Consumer Results

The application's `consume_messages()` function consumed the records using the dedicated consumer group.

| Metric | Result |
|---|---:|
| Messages received | 10 |
| Messages processed | 10 |
| Messages rejected | 0 |
| Committed offset | 10 |

Manual offset commits were verified.

## 6. Reconciliation

The integration test captured validated events through the application's validator wrapper while retaining the original validation implementation.

Verification results:

- Published and consumed event counts matched.
- All event IDs matched in order.
- Complete consumed telemetry payloads matched the published payloads.
- No messages were rejected.
- The committed offset advanced to 10.

Results:

- Event ID reconciliation: PASSED
- Full payload reconciliation: PASSED
- Offset reconciliation: PASSED

## 7. Test Execution

Explicit live integration test:

`pytest tests/integration/test_application_kafka_e2e.py -q -s`

Result:

`1 passed in 4.02s`

Full regression suite:

`pytest -q`

Result:

`512 passed, 1 skipped in 3.18s`

The one skipped test is the live Kafka integration test when its explicit execution environment flag is not enabled.

## 8. Scope and Limitations

This test verifies the event-builder-to-application-producer-to-Kafka-to-application-consumer path.

It does not independently verify:

- Full `sensor_simulator.main()` orchestration in the live integration test.
- Live Snowflake insertion.
- Snowflake row-count reconciliation.
- dbt model execution against live Snowflake.
- Production food-safety suitability of product reference thresholds.

The Snowflake work remains pending secure access and approved execution arrangements.

## 9. Conclusion

The application-level Kafka integration test passed.

Ten product-aware telemetry events were published through the application's producer, received and validated by its consumer, and reconciled against the original published payloads.

All ten messages were processed, zero were rejected, and the consumer committed offset 10.

This provides application-level integration evidence beyond the earlier direct Kafka client demonstrations.
