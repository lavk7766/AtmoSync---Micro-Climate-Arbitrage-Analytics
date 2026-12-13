# AtmoSync – Controlled Live Telemetry Validation

**Date:** 13 December 2026  
**Author:** Manash Mandal  
**Role:** Data Engineer  
**Branch:** manash

## 1. Objective

Validate newly generated synthetic telemetry through Apache Kafka and the PostgreSQL ingestion pipeline without modifying the shared database.

## 2. Test Configuration

- Kafka broker: localhost:9092
- Kafka topic: atmosync_live_demo_20261213
- Number of partitions: 1
- Number of containers: 5
- Generation rounds: 3
- Interval between rounds: 5 seconds
- Total telemetry events: 15
- Ingestion mode: Dry-run

## 3. Validation Results

| Metric | Result |
|---|---:|
| Generated events | 15 |
| Kafka acknowledged events | 15 |
| Received events | 15 |
| Valid events | 15 |
| Rejected events | 0 |
| Database insertions | 0 |
| Validation success rate | 100% |
| Initial database records | 25 |
| Final database records | 25 |

## 4. Pipeline Validation

The temporary Python producer successfully generated and published telemetry to Apache Kafka.

The PostgreSQL ingestion loader consumed and validated all 15 events without rejection.

Database connectivity was verified using the dedicated loader service account. The database record count remained unchanged.

## 5. Previous Validation

The automated dbt mart refresh implementation was previously validated with:

- 15 successful unit tests.
- Three successful database refresh cycles.
- Zero failed refresh cycles.
- Concurrency protection.
- Process cleanup safeguards.

## 6. Evidence

- 2026-12-13_live_telemetry_dryrun.txt
- 2026-12-13_database_verification.txt

## 7. Limitations and Pending Integration

- An independent synthetic producer was used because the team simulator timing correction is pending.
- Actual insertion of the new telemetry events requires team approval.
- Persistent alert integration remains pending.
- End-to-end near-real-time dashboard updates have not yet been verified.

## 8. Conclusion

The controlled telemetry validation was successful. All 15 synthetic events were delivered through Kafka and validated by the PostgreSQL ingestion loader with zero rejections.

The individual data engineering components have been validated independently. Final integrated system validation remains pending.