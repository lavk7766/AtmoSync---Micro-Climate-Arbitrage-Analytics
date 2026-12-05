# AtmoSync PostgreSQL Migration

## 1. Objective

Migrate the AtmoSync data platform from Snowflake to Supabase PostgreSQL following the expiration of the Snowflake trial.

## 2. Proposed Architecture

Python Sensor Simulator → Kafka → PostgreSQL Loader → Supabase PostgreSQL → dbt → Apache Superset

## 3. Database Configuration

- Platform: Supabase PostgreSQL
- Project: AtmoSync-Analytics
- PostgreSQL version: 17.12
- Region: Southeast Asia (Singapore)
- Connection method: Session Pooler

## 4. Database Schemas

| Schema | Purpose |
|---|---|
| raw | Store incoming and reference data |
| staging | Clean and standardize data |
| intermediate | Perform intermediate transformations |
| marts | Provide analytical outputs |

## 5. RAW Tables

1. raw_container_telemetry
2. raw_container_metadata
3. raw_market_prices
4. raw_commodity_prices
5. raw_commodity_price_monthly
6. raw_household_fridge_readings
7. raw_route_info
8. raw_sensor_readings
9. product_spoilage_reference

## 6. Role-Based Access Control

| Service Account | Responsibility |
|---|---|
| atmosync_loader_svc | Insert and retrieve RAW telemetry |
| atmosync_dbt_svc | Read RAW data and build analytical models |
| atmosync_reader_svc | Read approved analytical outputs |

Row-Level Security is enabled on all nine RAW tables. Eleven RLS policies have been configured.

## 7. Security Validation Results

| Test Category | Result |
|---|---|
| Loader permissions | 4/4 passed |
| dbt permissions | 6/6 passed |
| Reader permissions | 6/6 passed |
| Loader insertion and RLS | 6/6 passed |
| Analytical reader access | 6/6 passed |
| Total | 28/28 passed |

All three service accounts successfully authenticated.

Synthetic telemetry insertion was rolled back. The synthetic analytical test table was removed after validation.

## 8. Setup Scripts

- 01_setup.sql — Creates database schemas.
- 02_raw_tables.sql — Creates RAW tables.
- 03_security.sql — Configures roles, permissions and RLS policies.

Execute the scripts in numerical order when provisioning a new database.

The scripts have been validated against the existing Supabase database. Fresh-database installation remains unverified.

## 9. Credential Management

- Administrator credentials are stored locally in .env.postgres.
- Service account passwords are stored locally in .env.postgres.services.
- Both files are excluded from Git.
- Passwords must never be committed or shared publicly.
- Service accounts must receive only their required credentials through a secure channel.

## 10. Known Limitations

- Temporary authentication failures occurred following password rotation. Subsequent connection tests passed.
- Supabase pooler credential caching is a suspected cause, but has not been independently confirmed.
- Database storage limits must be considered before loading large datasets.
- Actual analytical model permissions require verification after dbt migration.
- Current SSL configuration encrypts connections but does not verify server identity.

## 11. Pending Migration Tasks

- Convert Kafka ingestion from Snowflake to PostgreSQL.
- Configure dbt-postgres.
- Convert Snowflake-specific SQL models.
- Load reference datasets.
- Validate data quality and duplicate handling.
- Configure Superset connectivity.
- Perform end-to-end pipeline testing.

## 12. Current Status

Database foundation and initial security validation completed on 5 December 2026.

Full pipeline migration is pending.

## Phase 2: Kafka-to-PostgreSQL Ingestion

Status: Implementation and validation completed on 5 December 2026.

### Loader Configuration

The PostgreSQL loader reads its dedicated configuration from `.env.postgres.loader` in the repository root.

Required configuration variables:

- POSTGRES_HOST
- POSTGRES_PORT
- POSTGRES_DATABASE
- POSTGRES_USER
- POSTGRES_PASSWORD
- POSTGRES_SSLMODE

Optional configuration:

- GPS_REQUIRED (default: true)

Use the restricted loader service account. Never commit actual credentials or share administrator configuration files.

### Connection Check

```bash
python ingestion/kafka_to_postgresql.py --check
```

### Automated Tests

```bash
python -m unittest ingestion.test_postgresql_loader -v
```

Result: 33/33 tests passed.

### Validation Summary

- Six Kafka messages processed successfully.
- Three valid records inserted.
- Three invalid messages quarantined per ingestion.
- Replay produced zero duplicate insertions.
- Initial ingestion consumer lag was zero.
- Synthetic database records were removed after testing.

Detailed validation results are available in `docs/evidence/2026-12-05_postgresql_ingestion_validation.md`.

Actual dataset migration, dbt PostgreSQL integration and Superset connectivity are planned for subsequent phases.
