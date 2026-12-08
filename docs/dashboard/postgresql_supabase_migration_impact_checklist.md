# PostgreSQL / Supabase Migration Impact Checklist

## 1. Current Status and Scope

- The team has indicated flexibility to use a suitable technology.
- PostgreSQL / Supabase is a migration option, not yet a confirmed or provisioned production target.
- The shared database owner, provisioning status, schema contract, migration schedule, and cutover plan must be confirmed.
- Snowflake remains the historical reference until the team confirms the replacement and its readiness.
- This checklist covers BI and Superset impact. It does not authorize production migration, shared database changes, or dashboard publication.

## 2. Confirm Before BI Changes

- [ ] Confirm the selected target: PostgreSQL, Supabase, or another approved option.
- [ ] Confirm the shared database has been provisioned and is reachable by authorized team members.
- [ ] Identify the database and schema names and the approved table/view names.
- [ ] Confirm the migration owner and the owner responsible for ingestion and dbt models.
- [ ] Obtain the approved column definitions, data types, timestamp conventions, and primary/unique key expectations.
- [ ] Confirm the access method, network requirements, SSL requirements, and read-only BI permissions.
- [ ] Confirm the migration/cutover plan and which source is authoritative during transition.
- [ ] Confirm who approves KPI definitions, alert thresholds, notification channels, and final dashboard publication.

Do not put passwords, tokens, or other credentials in this repository.

## 3. Upstream Pipeline Dependencies

The pipeline owner should assess and validate the following before BI reconfiguration:

- [ ] Migrate or reconnect the raw telemetry source and preserve the event payload structure.
- [ ] Map the existing Snowflake `ATMOSYNC.RAW` source contract to the approved PostgreSQL database/schema.
- [ ] Adapt the dbt profile and adapter for the selected PostgreSQL-compatible target.
- [ ] Review Snowflake `VARIANT` JSON extraction such as `event_payload:field` and replace it with appropriate PostgreSQL JSON/JSONB access and casts.
- [ ] Review Snowflake casts such as `::string`, `::float`, and `::timestamp_tz` for equivalent target data types and timezone handling.
- [ ] Replace Snowflake `QUALIFY ROW_NUMBER()` patterns with an equivalent CTE or subquery while preserving row-selection logic.
- [ ] Replace Snowflake `DATEDIFF('second', start, end)` expressions with equivalent timestamp arithmetic and epoch extraction.
- [ ] Preserve event deduplication, ordering, tie-breakers, and one-row-per-container semantics.
- [ ] Preserve freshness calculations, missing-data handling, and source-to-staging-to-mart lineage.
- [ ] Preserve spoilage exposure logic and coverage statuses, including `DEV_PLACEHOLDER`, `INSUFFICIENT_READINGS`, `INCOMPLETE_COVERAGE`, and `OBSERVED`.
- [ ] Preserve `is_assumption_based` and the distinction between observed exposure and unknown exposure.
- [ ] Run the approved dbt tests and reconcile raw, staging, intermediate, and mart results before BI sign-off.

BI must not independently change upstream transformation logic or claim that these checks passed without pipeline-owner evidence.

## 4. Superset and BI Responsibilities

After the target database and schema are confirmed:

- [ ] Add a separate PostgreSQL connection in Superset using approved connection details and read-only permissions.
- [ ] Retain the existing Snowflake connection as a reference until the team approves cutover.
- [ ] Verify that the expected staging and mart tables/views exist and that Superset can query them.
- [ ] Inspect actual column names, types, casing, timestamp/timezone behaviour, and units.
- [ ] Review SQL Lab queries, virtual datasets, calculated columns, metrics, and alert SQL for Snowflake-specific syntax.
- [ ] Adapt only the BI-owned SQL and validate its results against the approved source data.
- [ ] Preserve the distinction between historical staging telemetry and the latest-container mart.
- [ ] Recheck the staging Container ID filter and latest-mart Container ID filter scopes.
- [ ] Validate KPI definitions, null handling, data-quality scope, freshness scope, and displayed units.
- [ ] Verify commodity dataset lineage and the units used by each commodity series.
- [ ] Review all eight existing alert configurations and their source queries before any approved change.
- [ ] Test alert query results and notification delivery only after the relevant owners approve the thresholds and notification arrangements.

## 5. Data Meaning and Reporting Safeguards

- Keep household refrigerator reference data separate from shipping-container telemetry.
- Keep synthetic/test records distinguishable from operational measurements.
- Do not present global commodity benchmarks as local Indian market offers.
- Preserve commodity units: cocoa, Arabica, and Robusta are USD/kg; Palm Oil, Soybeans, Maize, and Thai Rice are USD/metric tonne in the inspected data dictionary.
- Treat unavailable commodity markers as missing values, not zero.
- Do not infer profitable arbitrage from global benchmark prices without local prices and relevant costs.
- Do not treat historical averages alone as approved alert thresholds.
- Do not hide missing readings or unusual measurements during migration validation.

## 6. BI Revalidation Evidence

Before BI sign-off, record evidence for:

- [ ] Database connection and read-only access.
- [ ] Dataset/table availability and column/type compatibility.
- [ ] Raw-to-staging-to-mart row counts and event/container coverage, supplied or confirmed by the pipeline owner.
- [ ] Duplicate event checks and latest-record selection.
- [ ] Timestamp timezone and freshness comparisons.
- [ ] Null handling and data-quality calculations.
- [ ] KPI values compared with independently verified SQL results.
- [ ] Filter scope and historical chart behaviour.
- [ ] Commodity source lineage and unit labels.
- [ ] Alert query results, threshold approval, and notification test evidence.
- [ ] Team review and explicit publication approval.

Record the test date, target database/schema, source snapshot or refresh identifier, expected result, actual result, and evidence location. Mark unavailable evidence as pending rather than passed.

### 6.1 PostgreSQL Telemetry Freshness Investigation — 8 December 2026

**Status: Investigation pending; upstream root cause not established.**

Read-only validation against `AtmoSync PostgreSQL` established:

- `staging.stg_container_telemetry` contains 25 records across five containers (CONT001–CONT005), with five readings per container.
- All 25 records have source type `synthetic_simulated` and belong to Kafka topic `atmosync_live_demo_20261206`, partition 0, offsets 0–24.
- All records share ingestion timestamp `2026-12-06 14:50:54.195453 UTC`.
- The latest event timestamps are approximately `2026-12-06 14:48:16 UTC`.
- The latest ingestion timestamps in staging and `marts.mart_container_latest` match.
- Independently calculated mart freshness was 45.65 hours at the time of validation. The Superset freshness KPI formula was verified and is functioning correctly.
- The staging topic/source aggregation returned only this one topic and source type.

**Access limitations:**

- The BI account was denied access to schemas `raw` and `realtime`.
- SQL Lab blocked the attempted `information_schema.tables` query.
- Therefore, raw-event delivery, Kafka producer/broker activity, consumer activity, and upstream ingestion continuity could not be independently verified.

**Pending pipeline-owner evidence:**

- Confirm whether newer events were produced after the recorded batch.
- Verify Kafka topic/partition activity, consumer progress, and ingestion job status.
- Confirm the expected ingestion schedule and last successful run.
- Provide authorized raw-to-staging reconciliation and refresh evidence.

Do not attribute the pause to a producer, broker, consumer, or dbt failure without supporting evidence. Do not mark upstream ingestion validation as passed. No production data, permissions, refresh jobs, or dashboard publication settings were changed during this investigation.

## 7. Dashboard 10 Publication Gate

Dashboard 10, `AtmoSync Container Monitoring Dashboard`, remains Draft and unpublished.

Do not publish or replace its current data sources until:

1. The target database and schema are confirmed by the team.
2. The pipeline owner provides migration and refresh evidence.
3. BI datasets, SQL, filters, KPI values, units, and alerts are revalidated.
4. Outstanding data-quality, metadata-coverage, and freshness limitations are disclosed.
5. The team gives explicit publication approval.

## 8. Ownership Boundary

**Pipeline / data owner:** database provisioning, ingestion, dbt migration, upstream schema, refresh schedule, and source-to-mart validation.

**BI / Superset owner:** Superset connection, BI SQL compatibility, datasets, filters, KPIs, dashboard behaviour, alert query review, and BI validation evidence.

**Team / project owner:** technology decision, ownership assignments, business definitions, thresholds, notification expectations, cutover approval, and dashboard publication approval.

A successful BI connection alone does not prove that the upstream migration or data is correct.
