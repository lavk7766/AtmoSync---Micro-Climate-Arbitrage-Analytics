
# AtmoSync - Python IoT Simulator and Kafka Run Guide

**Component owner:** Python IoT Simulator and Kafka - Aditya
**Last updated:** 3 December 2026
**Branch:** Aditya-Singh-Bisht

## 1. Prerequisites

The following environment is used for the Python simulator and Kafka integration.

- Windows with PowerShell
- Docker Desktop running
- Python 3.12.16
- Anaconda environment: `atmosync`
- Apache Kafka 4.4.0 running in Docker

Repository location:

```text
C:\Users\User\Desktop\AtmoSync-GitHub
```

Python interpreter:

```text
C:\Users\User\anaconda3\envs\atmosync\python.exe
```

At the beginning of a new PowerShell session, assign the Python interpreter:

```powershell
$python = "C:\Users\User\anaconda3\envs\atmosync\python.exe"
```

Verify that the interpreter exists:

```powershell
Test-Path $python
```

Expected result:

```text
True
```

Run commands from the repository root unless otherwise specified.

## 2. Start and Verify Kafka

Check whether the Kafka container is running:

```powershell
docker ps --filter "name=atmosync-kafka"
```

If the container exists but is stopped:

```powershell
docker start atmosync-kafka
```

Kafka connection:

```text
localhost:9092
```

Docker container:

```text
atmosync-kafka
```

Main telemetry topic:

```text
container_sensor_telemetry
```

Verify available Kafka topics:

```powershell
docker exec atmosync-kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --list
```

## 3. Product Reference Data

The product-aware simulator uses two reference datasets:

```text
data/reference/container_metadata.csv
data/reference/product_spoilage_reference.csv
```

The metadata connects each container to its assigned product.

The product reference CSV provides:

- Recommended minimum temperature.
- Recommended maximum temperature.
- Best temperature.
- Recommended minimum humidity.
- Recommended maximum humidity.
- Reference shelf-life information.

All five configured simulator containers must have valid product-reference mappings when product-aware simulation is enabled.

The reference thresholds are approved for prototype, simulation and integration-testing use only. They are not certified production food-safety limits.

The simulator also supports generic simulation when both reference datasets are unavailable. A partial reference-data configuration is rejected.

## 4. Configure the Simulator

Open:

```text
simulator/config.py
```

The main simulation settings include:

```python
NUM_CONTAINERS = 5
SIMULATION_INTERVAL_SECONDS = 5
MAX_EVENTS = None
```

`MAX_EVENTS` controls how many events are generated per run.

- `None`: Continuous simulation until manually stopped.
- `25`: Generate 25 events and stop.
- Other positive integers: Generate the specified number of events.

Temperature and humidity fault injection can be configured independently.

The fault configuration includes:

- Target container.
- Fault start delay.
- Fault duration.
- Temperature offset or humidity override.

Fault injection is evaluated against the assigned product reference.

## 5. Run the Python IoT Simulator

From the repository root:

```powershell
& $python -m simulator.sensor_simulator
```

The simulator:

1. Creates the configured container IDs.
2. Loads product references for the active containers.
3. Initializes the Kafka producer.
4. Creates configured temperature and humidity fault schedules.
5. Generates product-aware sensor readings.
6. Builds the nine-field telemetry event.
7. Validates the event.
8. Evaluates product-specific temperature and humidity alerts.
9. Updates alert lifecycle state.
10. Publishes valid telemetry events to Kafka.
11. Displays Kafka topic, partition and offset.

Press `CTRL+C` to stop continuous simulation.

## 6. Sensor Alert Evaluation and Lifecycle

Alert evaluation is implemented in:

```text
simulator/alert_evaluator.py
```

The evaluator compares temperature and humidity readings against the assigned product reference.

It identifies readings that are:

- Below the recommended minimum.
- Above the recommended maximum.
- Within the recommended range.

Alert lifecycle management is implemented in:

```text
simulator/alert_lifecycle.py
```

The lifecycle manager tracks:

| State | Meaning |
|---|---|
| NEW | First out-of-range observation |
| ONGOING | Further out-of-range observations |
| RECOVERED | Reading returns within the recommended range |

Ongoing readings update the active alert without generating repeated notifications.

Temperature and humidity alerts are tracked independently for each container.

**Implementation limitation:** Alert lifecycle state is currently maintained in memory during a simulator run. It is not persisted to Snowflake or a separate alert database. A simulator restart does not restore previous alert state.

Alert output is currently displayed by the Python simulator. The alert information is not added to the existing nine-field telemetry event.

## 7. Run the Kafka Consumer

Open a second PowerShell terminal.

Initialize the Python variable if necessary:

```powershell
$python = "C:\Users\User\anaconda3\envs\atmosync\python.exe"
```

Run:

```powershell
& $python -m kafka_client.consumer
```

The application consumer:

1. Connects to the configured Kafka topic.
2. Receives Kafka messages.
3. Decodes the message key and JSON payload.
4. Validates the complete telemetry event.
5. Rejects malformed JSON and invalid telemetry records.
6. Commits offsets manually after successful processing or explicit rejection.
7. Retries transient Kafka connection and offset-commit errors.
8. Displays received, processed and rejected message counts.
9. Closes the consumer when stopped.

The application consumer supports:

- Custom Kafka topic.
- Custom consumer group.
- Configurable message limit.
- Configurable offset reset behaviour.
- Configurable reconnection attempts and backoff.

Press `CTRL+C` to stop the consumer.

## 8. Controlled Producer-Consumer Test

For a finite simulator run, open:

```text
simulator/config.py
```

Temporarily configure:

```python
MAX_EVENTS = 25
```

Start the consumer in a separate PowerShell terminal before starting the simulator.

Example:

```powershell
& $python -c "from kafka_client.consumer import consume_messages; consume_messages(max_messages=25, group_id='atmosync_repeatability_demo_20261203', auto_offset_reset='latest')"
```

Start the simulator:

```powershell
& $python -m simulator.sensor_simulator
```

Expected results for a successful controlled run:

- 25 events generated.
- 25 events published.
- 25 messages received.
- 25 messages processed.
- 0 rejected messages.

Use a fresh consumer group name for each isolated test.

With `latest`, a fresh consumer group starts from the latest available position when it has no previously committed offset. Start the consumer before the producer to avoid missing test messages.

After the controlled run, restore:

```python
MAX_EVENTS = None
```

## 9. Verify Kafka Consumer Offset Progress

Use:

```powershell
docker exec atmosync-kafka /opt/kafka/bin/kafka-consumer-groups.sh --bootstrap-server localhost:9092 --describe --group atmosync_repeatability_demo_20261203
```

Important columns:

- `CURRENT-OFFSET`: Committed consumer position.
- `LOG-END-OFFSET`: End position of available records.
- `LAG`: Remaining records relative to the committed position.

A lag of zero indicates that the committed position has reached the log end at the time of inspection.

## 10. Run the Application-Level Kafka E2E Test

The automated application-level integration test is located at:

```text
tests/integration/test_application_kafka_e2e.py
```

It verifies the application components:

- Existing event builder.
- Telemetry event serializer.
- Event validator.
- `TelemetryProducer`.
- Actual Kafka broker.
- `consume_messages()`.

The test:

1. Creates a temporary Kafka review topic.
2. Generates two product-aware events per configured container.
3. Publishes the events using the application producer.
4. Consumes the messages using the application consumer.
5. Checks processed and rejected message counts.
6. Reconciles event IDs and complete payloads.
7. Verifies committed Kafka offsets.
8. Attempts to remove the temporary topic.

The main telemetry topic is not used by this test.

### Run the live test

First ensure Kafka is running.

Set the execution flag:

```powershell
$env:ATMOSYNC_RUN_KAFKA_E2E = "1"
```

Execute:

```powershell
& $python -m pytest .\tests\integration\test_application_kafka_e2e.py -q -s
```

Remove the environment flag after execution:

```powershell
Remove-Item Env:ATMOSYNC_RUN_KAFKA_E2E
```

Recorded verification on 3 December 2026:

| Metric | Result |
|---|---:|
| Events published | 10 |
| Events consumed | 10 |
| Events rejected | 0 |
| Published offsets | 0-9 |
| Committed offset | 10 |
| Event ID reconciliation | Passed |
| Full payload reconciliation | Passed |

The test uses a unique topic and consumer group. Verify topic cleanup after execution if necessary.

### Normal test-suite behaviour

The live E2E test is skipped when `ATMOSYNC_RUN_KAFKA_E2E` is not set to `1`.

This prevents normal automated testing from requiring a running Kafka broker.

## 11. Run Automated Tests

Run the complete regression suite:

```powershell
& $python -m pytest -q
```

Latest recorded regression result on 3 December 2026:

```text
512 passed, 1 skipped in 3.18s
```

The skipped test is the live Kafka E2E test when its explicit execution flag is not enabled.

To run the live Kafka E2E test separately, follow Section 10.

## 12. Current Implementation and Limitations

- Sensor telemetry is synthetic and uses `source_type = "synthetic_simulated"`.
- Each telemetry event contains nine fields.
- UUID event IDs are generated by the event builder.
- Temperature and humidity generation can use product-specific references.
- Temperature and humidity fault injection is supported.
- Alert evaluation and lifecycle tracking are implemented in Python.
- Alert lifecycle state is currently in memory.
- The Kafka producer uses `container_id` as its message key.
- The application consumer uses manual offset commits.
- Malformed and invalid telemetry records are explicitly rejected and skipped after committing their offsets.
- Kafka-to-Snowflake ingestion is handled separately.
- Historical product reference thresholds are prototype assumptions, not production food-safety limits.
- Illustrative waypoint routes must not be represented as verified transport-network routes.

## 13. Snowflake Integration Status

The Python/Kafka integration has been tested against the live local Kafka broker.

A Kafka-to-Snowflake loader dry-run was previously documented in:

```text
docs/evidence/2026-11-24_kafka_to_snowflake_loader_dry_run.md
```

That test consumed and validated seven Kafka events in dry-run mode.

Dry-run validation does not constitute live Snowflake insertion.

The following items remain dependent on secure Snowflake access and team coordination:

1. Verify the approved Snowflake connection.
2. Execute a controlled live insertion.
3. Reconcile Kafka and Snowflake row counts.
4. Verify loader reprocessing and idempotency.
5. Execute dbt models and tests against the live database.
6. Complete the integration handoff.

Never commit actual Snowflake credentials, passwords, private keys or populated `.env` files.

## 14. Supporting Evidence

Important evidence documents include:

```text
docs/evidence/2026-11-20_product_aware_simulator_kafka_integration.md
docs/evidence/2026-11-23_humidity_fault_kafka_integration.md
docs/evidence/2026-11-25_kafka_consumer_restart_recovery.md
docs/evidence/2026-11-25_kafka_consumer_group_rebalance.md
docs/evidence/2026-11-25_kafka_sustained_load_benchmark.md
docs/evidence/2026-12-03_application_producer_consumer_e2e.md
```

Additional broker, producer and consumer screenshots are stored under:

```text
docs/evidence/
```

## 15. Conclusion

The Python IoT simulator and Kafka application integration support product-aware sensor-event generation, scheduled temperature and humidity fault injection, telemetry validation, Kafka publication, consumer processing and manual offset management.

The application-level E2E integration test verified ten published and ten consumed events, with zero rejected messages and successful event ID, payload and offset reconciliation.

Snowflake live insertion, row-count reconciliation and live dbt execution remain separate integration dependencies.


## 16. Alert Evaluation and Lifecycle Separation

The Python simulator now evaluates temperature and humidity readings against the assigned product reference ranges.

The alert evaluator is implemented in:

`simulator/alert_evaluator.py`

Alert lifecycle management is implemented in:

`simulator/alert_lifecycle.py`

The lifecycle manager supports:

- NEW: First out-of-range observation.
- ONGOING: Subsequent observations while the parameter remains outside its range.
- RECOVERED: The parameter returns within its recommended range.

Temperature and humidity alert states are tracked independently for each container.

Alert evaluation and lifecycle information are currently handled separately from the nine-field telemetry event.

No alert-status, severity or recovery fields have been added to the existing Kafka telemetry schema.

Alert lifecycle state is currently maintained in memory during a simulator run and is not persisted to Snowflake.

The product-specific reference ranges remain approved for prototype, simulation and integration-testing use only. They are not certified production food-safety limits.
