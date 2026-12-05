# PostgreSQL Ingestion Validation Report

**Project:** AtmoSync – Micro-Climate Arbitrage Analytics
**Date:** 5 December 2026
**Phase:** 2 – Kafka-to-PostgreSQL Ingestion
**Contributor:** Manash Mandal
**Role:** Data Engineer
**Branch:** manash-postgresql-migration

## 1. Objective

Implement and validate a PostgreSQL-based telemetry ingestion pipeline as part of the migration from Snowflake to Supabase PostgreSQL.

## 2. Implementation

- Developed `ingestion/kafka_to_postgresql.py`.
- Implemented JSONB-based telemetry storage.
- Added sensor data and GPS validation.
- Implemented invalid-message quarantine with original payload preservation.
- Added database transaction management and rollback handling.
- Implemented bounded retries for database connection failures.
- Implemented manual Kafka offset commits after successful processing.
- Added duplicate prevention using Kafka topic, partition and offset.
- Configured independent, restricted PostgreSQL loader credentials.
- Added dry-run and database connection-check modes.

## 3. Automated Testing

Test file: `ingestion/test_postgresql_loader.py`

| Metric | Result |
|---|---:|
| Total tests | 33 |
| Passed | 33 |
| Failed | 0 |
| Errors | 0 |

Tests covered telemetry validation, invalid JSON, UTF-8 handling, null characters, quarantine failures, database retries, rollback failures, Kafka commit failures, multiple partitions and dry-run behaviour.

## 4. Live Integration Testing

Test topic: `atmosync_postgresql_test_20261205`

| Metric | Initial ingestion | Replay |
|---|---:|---:|
| Received messages | 6 | 6 |
| Valid messages | 3 | 3 |
| Rejected messages | 3 | 3 |
| Inserted records | 3 | 0 |
| Not newly inserted | 0 | 3 |
| Database records | 3 | 3 |

The initial ingestion consumer group committed offset 6 with zero consumer lag.

## 5. Quarantine Validation

Invalid messages included out-of-range humidity, invalid latitude and malformed JSON.

Across four ingestion and replay executions, 12 rejection occurrences were preserved in the local quarantine file. Repeated rejection entries are expected during replay.

## 6. Security Validation

The loader successfully connected using the restricted `atmosync_loader_svc` account.

Database credentials are maintained in a separate, Git-ignored configuration file. The loader does not require administrator credentials.

## 7. Database Cleanup

Three synthetic telemetry records were verified and removed using targeted SQL conditions.

The final database record count was zero, confirmed through both Supabase SQL Editor and the Python loader connection check.

## 8. Limitations

- Live testing used a single Kafka partition.
- Multiple-partition processing was tested using mocked messages.
- Actual network outage recovery was not tested.
- Quarantine storage currently uses a local filesystem.
- SSL encryption is enabled, but server identity verification is not configured.
- Duplicate prevention assumes consistent Kafka cluster and topic identity.
- Actual project dataset migration and dbt PostgreSQL integration remain pending.

## 9. Conclusion

The PostgreSQL ingestion pipeline successfully passed the planned automated and live integration tests. Valid telemetry was stored correctly, invalid messages were quarantined, Kafka offsets were committed, and repeated Kafka message positions did not produce duplicate database records.

Phase 2 implementation and validation are complete within the tested scope.
