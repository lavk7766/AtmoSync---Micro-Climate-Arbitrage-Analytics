# AtmoSync PostgreSQL End-to-End Validation

## 1. Overview

- Date: 06 December 2026
- Contributor: Manash Mandal
- Role: Data Engineer
- Branch: manash
- Database: Supabase PostgreSQL
- Transformation framework: dbt

## 2. Objective

Validate the migrated PostgreSQL data pipeline using
actual simulator-generated telemetry and prepare
analytical datasets for Apache Superset integration.

## 3. Pipeline Architecture

Python IoT Simulator
-> Apache Kafka
-> Python PostgreSQL Loader
-> Supabase PostgreSQL
-> dbt Transformations
-> Apache Superset

## 4. Dataset Loading Results

| Dataset | Records |
|---|---:|
| Container metadata | 5 |
| Product spoilage reference | 20 |
| Monthly commodity prices | 50518 |
| Latest commodity price series | 71 |
| Product price status | 21 |
| Container telemetry | 25 |
| Latest container mart | 5 |
| Spoilage risk mart | 5 |

## 5. Simulator and Kafka Integration

- Simulator branch: Aditya-Singh-Bisht
- Simulator commit: 90e9733
- Kafka broker version: 3.8.0
- Kafka topic: atmosync_live_demo_20261206
- Generated events: 25
- Containers: 5
- Events per container: 5
- Successfully published events: 25
- Consumer lag: 0

The simulator was executed using a separate Git
worktree to protect existing migration changes.

## 6. PostgreSQL Ingestion Results

| Metric | Result |
|---|---:|
| Received events | 25 |
| Valid events | 25 |
| Rejected events | 0 |
| Inserted records | 25 |

## 7. Duplicate Prevention

The same 25 Kafka events were replayed using
a separate consumer group.

- Received events: 25
- Newly inserted records: 0
- Duplicate insertions prevented: 25
- Final database count: 25

Result: PASS

## 8. dbt Transformation and Testing

- dbt-core: 1.12.6
- dbt-postgres: 1.11.0
- Selected data tests: 50
- Passed data tests: 50
- Warnings: 0
- Errors: 0
- Permission hook: PASS

The final dbt test summary reported PASS=51,
including 50 data tests and one project hook.

## 9. Analytical Mart Verification

| Mart | Records | Columns |
|---|---:|---:|
| mart_container_latest | 5 | 13 |
| mart_spoilage_risk | 5 | 16 |

The latest container mart provides current sensor
readings, GPS coordinates and event timestamps.

The spoilage risk mart provides product-specific
shelf-life calculations, risk classification and
data quality status.

All five containers returned NORMAL risk and
OBSERVED data quality during the short simulation.

## 10. Commodity Price Quality

- Monthly price records: 50518
- Valid positive prices: 50514
- Zero-price records: 4

Zero-price records are preserved in raw storage
but excluded from usable latest-price calculations.

Direct commodity price coverage is available for
banana and orange. The remaining 18 products
do not have matching price data.

## 11. Database Security

Dedicated service accounts are used for ingestion,
dbt transformations and BI access.

The BI reader account was successfully connected
and analytical dataset access was verified.

- Approved analytical read access: Enabled
- Analytical write access: Restricted
- Raw schema access: Restricted
- SSL connection: Required

Credentials are stored in ignored local environment
files and must not be committed to GitHub.

## 12. Superset Integration

The BI developer confirmed that all three
PostgreSQL marts are populated.

A reported dataset schema discrepancy was checked
directly in PostgreSQL. The two container marts
were confirmed to have different schemas.

Final Superset dashboard and chart verification
remains pending.

## 13. Evidence Screenshots

Location: docs/screenshots/2026-12-06/

1. bi_raw_access_restricted.png
2. bi_reader_connection.png
3. bi_reader_permissions.png
4. dbt_postgresql_run.png
5. dbt_postgresql_tests.png
6. duplicate_prevention.png
7. latest_container_readings.png
8. postgresql_dataset_counts.png
9. postgresql_mart_column_counts.png
10. postgresql_mart_schema_verification.png
11. spoilage_risk_calculation.png
12. spoilage_risk_classification.png
13. telemetry_container_counts.png

## 14. Limitations and Pending Work

- 50 of 62 available dbt data tests were executed.
- Historical sensor and household fridge datasets
  are not included in this PostgreSQL validation.
- Sustained temperature and humidity fault
  scenarios require further integration testing.
- Shelf-life calculations are assumption-based.
- Full arbitrage functionality remains unvalidated.
- Analytical marts require refresh after new
  telemetry ingestion.
- Final Superset dashboard verification is pending.
- The simulator contains a test-module dependency
  requiring pytest during execution.

## 15. Conclusion

The essential AtmoSync data pipeline from the
Python simulator through Kafka, PostgreSQL and dbt
was successfully validated using 25 simulated events.

All 50 selected dbt data tests passed, duplicate
prevention worked correctly, and analytical datasets
are available through a restricted BI reader account.

The essential data engineering pipeline is ready
for dashboard integration testing.