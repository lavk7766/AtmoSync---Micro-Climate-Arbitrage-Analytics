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

### 6.2 Dashboard 10 PostgreSQL Migration and UI Verification — 8 December 2026

**Status: PostgreSQL migration components verified in Superset; full dashboard publication validation remains pending.**

The following Dashboard 10 components were verified against the available PostgreSQL marts:

| Component | PostgreSQL source | Superset result / verification |
|---|---|---|
| Total Monitored Containers | `marts.mart_container_latest` | 5 |
| Average Container Temperature | `marts.mart_container_latest` | 7.27 °C |
| Average Container Humidity | `marts.mart_container_latest` | 91.83 %RH |
| Average Container Vibration | `marts.mart_container_latest` | 0.4732 g |
| Container Data Quality (%) | `marts.mart_spoilage_risk` | 100.00% |
| Data Freshness (Hours) | `marts.mart_container_latest` | 47.14 hours at dashboard verification |
| Container Health Overview | `marts.mart_spoilage_risk` | Five container records displayed |
| Commodity Price Validation Table | `marts.mart_product_price_status` | Loaded PostgreSQL records without Snowflake connection error |
| Commodity Latest Price Comparison | `marts.mart_product_price_status` | Three valid records displayed |

The migrated commodity comparison returned:

| Commodity | MAX(latest_price_per_kg) |
|---|---:|
| banana, europe | 1.10 |
| banana, us | 1.18 |
| orange | 0.75 |

A `commodity IS NOT NULL` filter was applied to exclude the null category. The chart was saved by overwriting the existing chart definition and verified on Dashboard 10.

**Dashboard layout and filter verification:**

- The broken duplicate Snowflake `Commodity Latest Price Comparison` entry was removed from the dashboard layout only. Its saved chart definition was not deleted.
- The PostgreSQL comparison chart remained visible with its three records after dashboard refresh.
- `Container ID` filter displayed five options.
- `Container ID (Latest KPI)` filter displayed five options.
- The commodity validation table loaded successfully from PostgreSQL without a Snowflake connection error.
- Dashboard 10 remained Draft and unpublished.

**Historical chart limitations:**

Historical telemetry, timestamp-gap, null-count, and commodity price-trend/change charts remain connected to Snowflake. They displayed connection error `390913 (08001)` because the Snowflake trial had ended and virtual warehouses were suspended. These chart definitions were preserved rather than replaced with incomplete latest-only PostgreSQL data.

The PostgreSQL marts currently inspected do not provide the full historical telemetry or previous-month/year commodity fields required to reproduce those charts accurately.

**Remaining validation:**

- Independently compare all displayed KPI values with a dated SQL evidence snapshot.
- Verify timestamp timezone, freshness, and source-data continuity after a confirmed upstream refresh.
- Validate alert queries, thresholds, and notification delivery.
- Obtain pipeline-owner evidence for upstream ingestion continuity and refresh status.
- Obtain team approval before dashboard publication.

This UI verification does not establish upstream pipeline continuity or complete historical chart migration. No production data, permissions, refresh jobs, or publication settings were changed as part of this dashboard verification.

### 6.3 PostgreSQL Spoilage-Risk and Telemetry Validation — 8 December 2026

**Status: Read-only SQL and Superset UI checks completed; telemetry continuity and operational spoilage prediction remain unverified.**

**Telemetry batch and latest-mart validation:**

- `staging.stg_container_telemetry` contained 25 records across five containers.
- All records belonged to source type `synthetic_simulated` and Kafka topic `atmosync_live_demo_20261206`.
- The inspected staging data contained only this one batch. Its first and last ingestion timestamps were identical: `2026-12-06 14:50:54.195453+00`.
- Kafka partition 0 contained 25 distinct offsets (0–24), with no duplicate offsets in this batch.
- All 25 staging records had unique, non-null event IDs and non-null temperature, humidity, vibration, event timestamp, and ingestion timestamp fields.
- Each container had five readings. Per-container event-time observation windows were only 0.585–1.136 seconds.
- `marts.mart_container_latest` contained five rows, one per container. All five latest records matched staging by event ID, event timestamp, and Kafka offset (20–24).
- All five latest records came from the same synthetic batch. No additional telemetry batch was found in the inspected PostgreSQL staging data.

**Spoilage-risk and product-reference validation:**

- `marts.mart_spoilage_risk` contained five rows for five distinct containers, with no duplicate or null container IDs and no null risk or data-quality statuses.
- All five rows had `data_quality_status = 'OBSERVED'`, `risk_level = 'NORMAL'`, and `is_assumption_based = true`.
- Each container had five readings. Cumulative aging was approximately 0.00016–0.00032 hours, and remaining shelf life was approximately 99.9998–100%.
- All five product names (apple, banana, orange, tomato, and strawberry) matched their corresponding rows in `staging.stg_product_spoilage_reference`.
- Each `initial_shelf_life_hours` value matched the minimum shelf-life value in its product reference range.
- Latest temperature and humidity readings for all five containers were within the corresponding reference ranges.
- These checks establish reference matching and consistency of the current snapshot. They do not establish the accuracy of long-term spoilage predictions, continuous in-transit exposure, or product safety.
- The very short observation windows explain why calculated aging is negligible. The current `NORMAL` labels should not be presented as independently validated operational risk assessments.

**Superset inspection and publication status:**

- The `marts.mart_spoilage_risk` dataset exposes 16 columns, including `risk_level`, `remaining_shelf_life_pct`, `reading_count`, `cumulative_aged_hours`, `unknown_exposure_hours`, and `is_assumption_based`.
- A raw-record chart preview displayed all five container records and confirmed that all were assumption-based, with five readings each.
- The BI account denied access to `information_schema.columns`; the dataset column list was inspected through the Superset UI instead.
- Dashboard 10, `AtmoSync Container Monitoring Dashboard`, was confirmed to remain Draft and unpublished.

**Outstanding validation and ownership:**

- Pipeline/data owner to confirm expected ingestion schedule, source availability, and last successful upstream refresh.
- Pipeline/data owner to provide evidence of additional telemetry batches and an appropriately representative observation period.
- Model owner to review spoilage calculation logic, exposure assumptions, risk thresholds, and the interpretation of `NORMAL`.
- BI owner to complete remaining dashboard and alert query/threshold/notification verification.
- Team to review limitations and provide explicit approval before publication.

These checks were read-only. No production data, dbt models, permissions, refresh jobs, alert settings, shared dataset definitions, or dashboard publication settings were changed.

## 6.4 Existing Superset Alert Audit and PostgreSQL Migration Gaps — 8 December 2026

**Scope and safety:**

- Inspected all eight existing Superset alerts through their configuration pages.
- All eight alerts were active and configured against the `AtmoSync Snowflake` database.
- All were scheduled daily at 00:00 UTC, with a four-hour grace period and 90-day log retention.
- Email notifications and dashboard attachments were configured.
- Configuration pages were inspected and exited using Cancel. No alert settings were saved, triggered, or modified.
- Last-run information was visible for only three alerts in the inspected list; successful execution of all eight alerts was not established.

**Container alert migration assessment:**

- `Container Data Quality Alert` checks non-null temperature, humidity, and event timestamp values and triggers below 100%.
- Its PostgreSQL-equivalent read-only check returned 100.00% completeness across five rows, with zero incomplete rows.
- This definition does not cover vibration completeness, duplicate events, freshness, or expected container coverage.
- `AtmoSync Data Freshness Alert` checks the age of the latest ingestion timestamp and triggers above 24 hours.
- The PostgreSQL latest-container mart contained five rows with non-null ingestion timestamps. All five containers had the same ingestion timestamp and were approximately 50.27 hours old when inspected, exceeding the existing 24-hour threshold.
- PostgreSQL can represent both metric calculations, but the stale snapshot requires pipeline-owner review. The expected ingestion schedule and last successful upstream refresh remain unconfirmed.
- The existing global maximum-ingestion calculation should also be reviewed for per-container freshness coverage before migration.

**Commodity alert migration assessment:**

- Inspected six active commodity alerts: Thai rice 5%, soybeans, palm oil, maize, coffee (Arabica), and cocoa.
- Their existing SQL queries use Snowflake commodity price sources and their configured thresholds are respectively greater than 550, 600, 1250, 260, 8, and 6.
- The inspected PostgreSQL `marts.mart_product_price_status` contained price rows for banana and orange, while the six alert benchmark commodities had no matching price data.
- These six alerts cannot currently be migrated as equivalent PostgreSQL alerts using the inspected mart.
- Before migration, the data owner must provide matching benchmark records and confirm price units, currency, commodity definitions, latest-row selection, and threshold equivalence.
- Several commodity queries order by price month without an additional tie-breaker. Deterministic latest-row selection should be reviewed during any approved migration.

**Related spoilage-risk context:**

- `marts.mart_spoilage_risk` grouped to five containers, all with `data_quality_status = 'OBSERVED'`, `risk_level = 'NORMAL'`, and `is_assumption_based = true`.
- These statuses do not independently validate operational product risk or safety and should not be substituted for the existing data-quality alert definition.

**Pending ownership and approval:**

- Pipeline/data owner to confirm ingestion continuity, expected refresh schedule, and remediation of the stale five-container snapshot.
- Commodity data owner to provide the six missing benchmark series and confirm units, currency, and business thresholds.
- BI owner to design and validate PostgreSQL alert equivalents only after source and business definitions are approved.
- Team/project owner to approve any alert schedule, threshold, notification, recipient, or dashboard-attachment changes before implementation.

No alert configuration, database data, production settings, refresh jobs, or dashboard publication settings were changed during this audit. Dashboard 10 remains Draft and unpublished.


## 6.5 Existing Dashboard Chart Audit and PostgreSQL Migration Gaps — 9 December 2026

**Scope and verification method:**

- Inspected the saved configurations and query results of all 21 charts previously displaying Snowflake connection errors on Dashboard 10.
- Each inspected chart was still configured against an existing Snowflake source.
- Query previews returned zero rows because Snowflake connection error `390913 (08001)` reported that the free trial had ended and virtual warehouses were suspended.
- These results establish that the saved charts could not be queried during this audit. They do not establish that the underlying Snowflake datasets are empty or that the original chart definitions are invalid.
- No chart definitions, datasets, database connections, dashboard settings, or publication settings were modified.

**Telemetry chart audit — 13 charts:**

- `Container Temperature by Time`: `staging.stg_container_telemetry`; event-time line chart with average temperature by container.
- `Container Humidity by Time`: `staging.stg_container_telemetry`; event-time line chart with average humidity by container.
- `Container Vibration by Time`: `staging.stg_container_telemetry`; event-time line chart with average vibration by container.
- `Active Containers (Last 24 Hours)`: `staging.stg_container_telemetry`; distinct container count with a last-24-hours event-time filter.
- `Temperature NULL Readings`: `staging.stg_container_telemetry`; total null temperature count.
- `Temperature NULL Readings Over Time`: `staging.stg_container_telemetry`; hourly null temperature count.
- `Humidity NULL Readings Over Time`: `staging.stg_container_telemetry`; hourly null humidity count.
- `Telemetry Records by Container`: `staging.stg_container_telemetry`; event record count by container.
- `Temperature and Humidity NULL Counts by Container`: `staging.stg_container_telemetry`; temperature and humidity null counts by container.
- `Observed Timestamp Gap Distribution`: `STAGING.vw_timestamp_gap_distribution`; interval count by gap category.
- `Maximum Inter-Event Gap by Container`: `STAGING.vw_max_timestamp_gap_by_container`; maximum gap seconds by container.
- `Long Timestamp Gaps by Container`: `STAGING.vw_long_timestamp_gaps_by_container`; long-gap count by container.
- `Telemetry Sampling Consistency (%)`: `STAGING.vw_telemetry_sampling_consistency`; maximum sampling-consistency percentage.

**Telemetry migration assessment:**

- All 13 inspected charts were blocked by the same Snowflake connection failure.
- The current PostgreSQL `marts.mart_container_latest` contains five latest-state rows, one per container. It does not provide the full event history, hourly observations, historical null counts, or event-to-event intervals needed to reproduce these charts.
- The inspected staging evidence was a small synthetic batch, not a representative historical observation period. It is insufficient to validate historical gap distributions or sampling consistency.
- Do not recreate historical charts using latest-state rows or treat the current five-row snapshot as equivalent telemetry history.
- Equivalent migration requires an approved PostgreSQL telemetry-history source with adequate event-time coverage, followed by chart-level SQL, filter, and result validation.

**Commodity chart audit — 8 charts:**

- `Commodity Prices by Market`: `raw.raw_commodity_prices`; average price per kg by market, with commodity as a dimension.
- `Cocoa Latest Price`: `STAGING.MART_COMMODITY_PRICE_DASHBOARD`; maximum latest price filtered to cocoa.
- `Cocoa MoM Change`: `STAGING.MART_COMMODITY_PRICE_DASHBOARD`; maximum month-over-month percentage filtered to cocoa.
- `Cocoa YoY Change`: `STAGING.MART_COMMODITY_PRICE_DASHBOARD`; maximum year-over-year percentage filtered to cocoa.
- `Cocoa Historical Price Trend`: `staging.stg_commodity_price_monthly`; monthly maximum cocoa price.
- `Commodity Year-over-Year Change (%)`: `STAGING.MART_COMMODITY_PRICE_DASHBOARD`; maximum YoY percentage by commodity.
- `Commodity Month-over-Month Change (%)`: `STAGING.MART_COMMODITY_PRICE_DASHBOARD`; maximum MoM percentage by commodity.
- `Commodity Price Overview Table`: `STAGING.MART_COMMODITY_PRICE_DASHBOARD`; raw-record table containing commodity, latest month and price, unit, previous-month and previous-year prices, and MoM/YoY percentages.

**Commodity migration assessment:**

- All eight inspected charts were blocked by the Snowflake connection failure.
- The inspected PostgreSQL `marts.mart_product_price_status` contained only three matched price rows: banana (Europe and US) and orange. The six existing alert benchmark commodities (Thai rice, soybeans, palm oil, maize, Arabica coffee, and cocoa) were not represented.
- This PostgreSQL dataset does not provide equivalent raw market coverage, cocoa history, or complete latest/previous-period comparison fields for the inspected charts.
- Do not substitute the three matched PostgreSQL rows for the full commodity dashboard source or present partial coverage as a complete market comparison.
- Equivalent migration requires approved PostgreSQL commodity price history and benchmark coverage, confirmed units and currency, deterministic latest-period selection, and chart-level validation.

**Migration status and ownership:**

- The audit confirms 21 saved charts remain dependent on unavailable Snowflake sources and could not be queried during inspection.
- None of these 21 charts is confirmed as migrated or successfully revalidated against PostgreSQL by this audit.
- Pipeline/data owners must confirm availability and approved migration of the required telemetry history and commodity price sources.
- BI owner can validate PostgreSQL chart equivalents only after those sources and business definitions are available.
- Any chart retirement, replacement, dashboard modification, or publication remains subject to team approval.

Dashboard 10 remains Draft and unpublished. No Snowflake billing, warehouse, database, dataset, chart, alert, production data, or dashboard publication settings were changed during this audit.

## 6.6 PostgreSQL Commodity Chart Replacements — 10 December 2026

**Source and validation scope:**

- Created and queried new PostgreSQL-backed chart replacements using `marts.mart_commodity_price_dashboard` in the `AtmoSync PostgreSQL` database.
- Kept the original Snowflake chart definitions intact; the replacements were saved as separate charts.
- The source contains 71 commodity series. Latest-row comparisons use the `is_latest = TRUE` filter.
- The seven approved commodity chart replacements were created and saved:

  1. `Cocoa Latest Price – PostgreSQL`
  2. `Cocoa MoM Change – PostgreSQL`
  3. `Cocoa YoY Change – PostgreSQL`
  4. `Cocoa Historical Price Trend – PostgreSQL`
  5. `Commodity Year-over-Year Change (%) – PostgreSQL`
  6. `Commodity Month-over-Month Change (%) – PostgreSQL`
  7. `Commodity Price Overview Table – PostgreSQL`

**Validation evidence:**

- Cocoa latest-price KPI returned 5.75 $/kg.
- Cocoa MoM and YoY KPIs returned -2.87% and -3.36%, respectively.
- Cocoa historical trend returned 802 monthly records from January 1960 through October 2026, with no missing monthly dates or null price values in the inspected result.
- Commodity YoY and MoM comparisons each returned 71 commodity records. Their results included both positive and negative changes.
- The overview table was corrected to filter `is_latest = TRUE`; the refreshed output showed one latest-row record per displayed commodity, with price month, current and prior-period prices, unit, and percentage changes.
- The overview table sample confirmed October 2026 values for aluminum and cocoa, consistent with the corresponding comparison charts.
- Barley is an important freshness exception: its latest available row was August 2020. The `is_latest` flag selects the latest available record for a commodity; it does not guarantee that every commodity has current-period data.

**Remaining commodity limitation:**

- `Commodity Prices by Market` remains blocked. The inspected PostgreSQL mart does not provide the market-level coverage required to reproduce the original chart.
- Do not represent the seven replacements as a complete migration of all eight commodity charts.

**Dashboard and change boundary:**

- The seven new charts were saved as separate PostgreSQL charts. They have not been approved for dashboard cutover or publication.
- Dashboard 10 remains Draft and unpublished. No original Snowflake chart definitions were overwritten, and no production data, ingestion jobs, alert settings, or publication settings were changed.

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