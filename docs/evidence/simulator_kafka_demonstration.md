# AtmoSync â€” Simulator to Kafka Demonstration Evidence

**Evidence date:** 28 November 2026
**Owner:** Aditya Singh Bisht â€” Python IoT Simulator & Apache Kafka
**Repository branch at latest check:** `Aditya-Singh-Bisht`
**Related commits:** `527611c` (time-window telemetry fixtures) and `19c411f` (route and economic opportunity integration)

## 1. Purpose

This record documents a controlled live demonstration of the AtmoSync Python telemetry simulator publishing events to Apache Kafka and a separate Python consumer reading and processing those events.

The demonstration proves the simulator-to-Kafka-to-consumer path for a finite batch. It does **not** prove Kafka-to-Snowflake ingestion, dbt transformations, Superset dashboard refresh, or production-scale performance.

## 2. Demonstrated pipeline

```text
Python IoT simulator
  â”œâ”€ generates telemetry for CONT001â€“CONT005
  â”œâ”€ applies scheduled temperature and humidity overrides to CONT001
  â”œâ”€ validates each event
  â””â”€ publishes JSON events
          |
          v
Apache Kafka broker (localhost:9092)
  â””â”€ topic: container_sensor_telemetry
          |
          v
Python Kafka consumer
  â”œâ”€ reads messages using a dedicated consumer group
  â”œâ”€ decodes key and JSON value
  â”œâ”€ processes each message
  â””â”€ commits offsets after successful processing
```

## 3. Environment and configuration used

| Setting | Demonstrated value |
|---|---|
| Kafka container | `atmosync-kafka` |
| Kafka image | `apache/kafka:4.4.0` |
| Broker address | `localhost:9092` |
| Topic | `container_sensor_telemetry` |
| Topic partitions | 1 |
| Topic replication factor | 1 |
| Simulator | `simulator.sensor_simulator` |
| Producer class | `kafka_client.producer.TelemetryProducer` |
| Consumer function | `kafka_client.consumer.consume_messages` |
| Consumer group | `atmosync_review_demo_20261128_run1` |
| Event interval | 5 seconds between simulator cycles |
| Event limit | 50 total events for this run |
| Simulated containers | 5 |
| Source label | `synthetic_simulated` |

The 50-event limit and enabled humidity fault were applied at runtime in the demonstration command. The repository's normal simulator configuration remains continuous by default (`MAX_EVENTS = None`); the demonstration did not require changing the tracked configuration file.

## 4. Telemetry event structure

Each published event retained the existing nine-field event schema:

| Field | Meaning |
|---|---|
| `event_id` | Unique event identifier (UUID) |
| `container_id` | Container identifier, such as `CONT001` |
| `timestamp` | Timezone-aware event timestamp, serialized in UTC with `Z` |
| `temperature_c` | Synthetic temperature reading in Â°C |
| `humidity_pct` | Synthetic relative humidity percentage |
| `vibration_g` | Synthetic vibration reading in g |
| `latitude` | Simulated latitude |
| `longitude` | Simulated longitude |
| `source_type` | `synthetic_simulated` |

The producer used the `container_id` as the Kafka message key and JSON serialization for the message value.

## 5. Controlled abnormal-condition scenarios

Both fault injectors targeted `CONT001` (Apple). The product reference used during the run specified a recommended temperature range of -1Â°C to 4Â°C and humidity range of 90% to 95%.

| Scenario | Scheduled interval (UTC) | Injected value | Observed behaviour |
|---|---|---:|---|
| Temperature excursion | 15:45:43.592813 to 15:46:13.592813 (end exclusive) | 9.0Â°C | Readings at 15:45:43 through 15:46:09 showed 9.0Â°C; by 15:46:14 temperature had returned to 2.12Â°C |
| Humidity excursion | 15:45:48.592813 to 15:46:18.592813 (end exclusive) | 75.0% | Readings from 15:45:48 through 15:46:14 showed 75.0%; by 15:46:19 humidity had returned to 90.26% |

The values were synthetic test overrides, not measurements from a physical shipment. They demonstrate fault injection and recovery behaviour, not food-safety certification or a production spoilage threshold.

## 6. Execution procedure

Run the commands from the repository root in two separate PowerShell terminals. Set `$python` in each terminal session.

### 6.1 Pre-check the broker and topic

```powershell
docker ps --filter "name=atmosync-kafka"

docker exec atmosync-kafka `
    /opt/kafka/bin/kafka-topics.sh `
    --bootstrap-server localhost:9092 `
    --describe `
    --topic container_sensor_telemetry
```

At the time of this demonstration, the broker was running and the topic existed with one partition.

### 6.2 Terminal 1 â€” start the consumer first

```powershell
$python = "C:\Users\User\anaconda3\envs\atmosync\python.exe"

& $python -c "from kafka_client.consumer import consume_messages; consume_messages(max_messages=50, group_id='atmosync_review_demo_20261128_run1', auto_offset_reset='latest')" |
    Tee-Object -FilePath .\kafka_review_consumer.log
```

Wait several seconds for the consumer to connect and subscribe before starting the simulator.

### 6.3 Terminal 2 â€” start a finite simulator run

```powershell
$python = "C:\Users\User\anaconda3\envs\atmosync\python.exe"

& $python -c "import simulator.sensor_simulator as s; s.MAX_EVENTS = 50; s.TEMPERATURE_FAULT_ENABLED = True; s.HUMIDITY_FAULT_ENABLED = True; s.main()" |
    Tee-Object -FilePath .\kafka_review_simulator.log
```

This sets the event limit and enables the optional humidity fault in memory for this process. It does not edit `simulator/config.py`.

### 6.4 Verify saved log summaries

```powershell
Write-Host "`n========== PRODUCER SUMMARY =========="
Get-Content .\kafka_review_simulator.log -Tail 8

Write-Host "`n========== CONSUMER SUMMARY =========="
Get-Content .\kafka_review_consumer.log -Tail 12
```

## 7. Observed results

### 7.1 Message reconciliation

| Measure | Observed result |
|---|---:|
| Events generated by simulator | 50 |
| Events published by producer | 50 |
| Messages received by consumer | 50 |
| Messages processed by consumer | 50 |
| Messages rejected by consumer | 0 |
| Per-container events | 10 each across 5 containers |

### 7.2 Kafka broker evidence

The producer output reported the following broker metadata:

| Metadata | Observed result |
|---|---|
| Topic | `container_sensor_telemetry` |
| Partition | `0` |
| First offset in this batch | `1278` |
| Last offset in this batch | `1327` |
| Offset range | 50 contiguous offsets |

### 7.3 Per-container reconciliation

| Container | Messages processed |
|---|---:|
| `CONT001` | 10 |
| `CONT002` | 10 |
| `CONT003` | 10 |
| `CONT004` | 10 |
| `CONT005` | 10 |
| **Total** | **50** |

## 8. Evidence files

The demonstration generated two local log files in the repository root:

| File | Evidence contained |
|---|---|
| `kafka_review_simulator.log` | Event payloads, validation messages, Kafka topic/partition/offset metadata, producer close and generated/published totals |
| `kafka_review_consumer.log` | Received event payloads, consumer completion, received/processed/rejected totals |

These logs were inspected after the run. The producer log ended with `Total events generated: 50` and `Total events published: 50`. The consumer log ended with `Messages received: 50`, `Messages processed: 50`, and `Messages rejected: 0`.

Keep the logs as local review evidence. Before committing them, check repository policy and whether logs should be stored as a small redacted evidence artifact rather than as raw console output.

## 9. What this demonstration proves â€” and what it does not

### Proven by this run

- The Python simulator connected to the configured Kafka broker.
- 50 valid synthetic telemetry events were published to `container_sensor_telemetry`.
- The broker returned partition and offset metadata for the published records.
- A separate consumer group read and processed the same 50 events.
- The consumer reported zero rejected messages.
- Normal telemetry, temperature excursion, humidity excursion and recovery were observed for `CONT001`.
- Ten events were processed for each of the five configured containers.

### Not proven by this run

- Kafka-to-Snowflake insertion or Snowflake row-count reconciliation.
- dbt model execution, transformations or freshness.
- Superset dashboard rendering or alert delivery.
- Production throughput, zero lag, high availability or multi-broker durability.
- Physical GPS tracking; the coordinates were simulator-generated.
- Commercial profitability or food-safety outcomes.

The demonstrated topic had one partition and replication factor one. No throughput or end-to-end latency benchmark was calculated from this run.

## 10. Next integration step

The next separate proof is Kafka-to-Snowflake ingestion using the team's existing `ingestion/kafka_to_snowflake.py` loader, after Snowflake service-account access and the local `.env` configuration are provisioned securely.

Use a dedicated review topic for that test rather than replaying the existing `container_sensor_telemetry` topic. Run the loader's connection check and dry-run before any live insert, then reconcile Kafka topic/partition/offset coordinates against rows in `ATMOSYNC.RAW.RAW_CONTAINER_TELEMETRY`. Test repeated Kafka coordinates separately from duplicate `event_id` values, since the loader's raw-table `MERGE` keys on topic/partition/offset.

## 11. Review summary

On 28 November 2026, the AtmoSync simulator-to-Kafka demonstration published 50 synthetic events for five containers. The consumer received and processed all 50 messages with zero rejections. Controlled temperature and humidity excursions for `CONT001` were visible in the consumed messages, followed by recovery to normal generated readings. This provides evidence for the Python simulator and Kafka portion of the pipeline. Snowflake ingestion and downstream analytics remain separate integration steps requiring their own evidence.
