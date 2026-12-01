# Production Spoilage Mart Validation Checklist

## Purpose

Reusable read-only validation checklist for
`ATMOSYNC.MARTS.MART_SPOILAGE_RISK`.

This checklist is intended for use after an approved production
dbt refresh. It records the checks required to establish source
coverage, data quality, freshness, uniqueness, and model consistency.

## Safety Rules

- Run production validation queries as read-only SELECT statements.
- Do not trigger a production dbt run or refresh without explicit
  approval from the pipeline owner.
- Do not modify production tables, staging objects, or shared models.
- Record the query execution time, database, schema, and role.
- Preserve query output or screenshots as evidence.
- A successful query execution is not automatically a passing
  validation result.
- Do not publish Superset Dashboard 10 until validation and
  publication approval are complete.

## 1. Refresh and Execution Evidence

- [ ] Confirm the production dbt execution owner.
- [ ] Confirm the approved production refresh schedule.
- [ ] Confirm the execution mechanism (scheduler, CI/CD, or other).
- [ ] Confirm that `mart_spoilage_risk` is included in the production run.
- [ ] Record the latest successful execution timestamp.
- [ ] Confirm whether the mart is refreshed after staging updates.
- [ ] Capture the execution target and model-level result.
- [ ] Distinguish model execution evidence from dbt test execution
      evidence.

**Acceptance:** An identified owner, documented schedule, and
verifiable successful production execution are available.

## 2. Raw-to-Staging Reconciliation

- [ ] Compare raw and staging telemetry row counts.
- [ ] Compare distinct event IDs.
- [ ] Check null and blank event IDs.
- [ ] Check null and blank container IDs.
- [ ] Identify duplicate event IDs in raw data.
- [ ] Verify the staging deduplication rule.
- [ ] Check whether duplicate ingestion timestamps create ties.
- [ ] Confirm that the retained record is the intended latest copy.

**Acceptance:** Every difference between raw and staging is explained
by documented transformation or deduplication logic.

## 3. Operational Container Metadata Coverage

- [ ] List distinct container IDs in staging telemetry.
- [ ] Compare them with distinct container IDs in staging metadata.
- [ ] Identify telemetry containers without matching metadata.
- [ ] Verify metadata availability for CONT001 through CONT005.
- [ ] Identify placeholder and synthetic metadata records.
- [ ] Confirm the authoritative metadata source and ownership.
- [ ] Confirm the intended treatment of missing metadata.
- [ ] Review whether the model's INNER JOIN is appropriate.

**Acceptance:** Every operational container expected in the mart has
valid, approved metadata, or its exclusion is explicitly documented
and accepted by the relevant owner.

## 4. Mart Coverage and Uniqueness

- [ ] Record the production mart row count.
- [ ] Record the distinct container count.
- [ ] Check for duplicate container IDs.
- [ ] Compare expected eligible containers with mart containers.
- [ ] Identify containers excluded by metadata or product joins.
- [ ] Confirm whether test and synthetic containers should be included.
- [ ] Verify the expected output grain: one row per container.

**Acceptance:** No duplicate container rows exist, and every missing
expected container has an explained and approved reason.

## 5. Nulls, Validity, and Calculation Bounds

Check the relevant mart fields:

- [ ] `CONTAINER_ID`
- [ ] `PRODUCT_NAME`
- [ ] `LATEST_TEMPERATURE_C`
- [ ] `INITIAL_SHELF_LIFE_HOURS`
- [ ] `CUMULATIVE_AGED_HOURS`
- [ ] `REMAINING_SHELF_LIFE_HOURS`
- [ ] `REMAINING_SHELF_LIFE_PCT`
- [ ] `RISK_LEVEL`
- [ ] `UNKNOWN_EXPOSURE_HOURS`
- [ ] `READING_COUNT`
- [ ] `DATA_QUALITY_STATUS`
- [ ] `LAST_READING_AT`
- [ ] `IS_ASSUMPTION_BASED`

Validate:

- [ ] Initial shelf life is positive.
- [ ] Cumulative ageing is non-negative.
- [ ] Remaining shelf life is between zero and initial shelf life.
- [ ] Remaining percentage is between zero and 100.
- [ ] Risk classification matches the approved thresholds.
- [ ] Reading count is consistent with eligible source readings.
- [ ] Unknown exposure is non-negative.
- [ ] Data-quality status is consistent with the model logic.
- [ ] Assumption-based outputs are clearly identified.

**Acceptance:** No unexplained nulls, invalid values, or calculation
bound violations remain.

## 6. Freshness and Source-to-Mart Consistency

- [ ] Record latest raw telemetry ingestion timestamp.
- [ ] Record latest staging telemetry ingestion timestamp.
- [ ] Record latest operational event timestamp per container.
- [ ] Record latest metadata ingestion timestamp.
- [ ] Record latest mart reading timestamp.
- [ ] Separate operational records from synthetic/test records.
- [ ] Compare mart latest readings against eligible staging readings.
- [ ] Verify the latest event ID and event timestamp per container.
- [ ] Confirm whether the mart reflects the latest approved refresh.
- [ ] Document the expected freshness SLA with the pipeline owner.

**Acceptance:** Source-to-mart results reconcile for every eligible
container, and freshness meets an agreed SLA. Do not treat the newest
synthetic event as evidence of operational freshness.

## 7. Model Assumptions Requiring Owner Review

### Metadata selection
- [ ] Review `ROW_NUMBER()` ordering by `INGESTED_AT DESC`.
- [ ] Decide whether a deterministic secondary tie-breaker is needed.

### Product matching
- [ ] Review the product-name-only join.
- [ ] Confirm whether product stage or variety must be included.

### Humidity
- [ ] Confirm whether humidity should affect ageing or risk.
- [ ] Document the current limitation: humidity is selected but does
      not influence the current ageing or risk calculation.

### Observation intervals
- [ ] Confirm the 1-to-15-second observed interval rule.
- [ ] Confirm treatment of intervals greater than 15 seconds.
- [ ] Review `UNKNOWN_EXPOSURE_HOURS` and incomplete coverage.
- [ ] Confirm whether insufficient readings should block risk output.

### Assumption-based results
- [ ] Review the hardcoded `IS_ASSUMPTION_BASED = TRUE`.
- [ ] Agree how assumption-based and observed results are presented.
- [ ] Ensure a NORMAL classification is not presented as proof of
      actual product safety.

**Acceptance:** The spoilage model owner has reviewed and documented
the assumptions and accepted the intended interpretation of outputs.

## 8. Existing dbt Test Coverage

The following tests were identified in the reviewed `origin/manash`
branch:

| Test | Existing purpose |
|---|---|
| `assert_spoilage_unique_container` | One mart row per container |
| `assert_spoilage_risk_bounds` | Shelf-life and percentage bounds |
| `assert_spoilage_risk_levels` | Risk threshold consistency |
| `assert_spoilage_product_unique` | Product and stage uniqueness |
| `assert_spoilage_humidity_valid` | Humidity reference bounds |
| `assert_container_product_in_spoilage_reference` | Metadata product matching |
| `warn_container_metadata_dev_placeholder` | Warn on placeholder metadata |

These tests do not, by themselves, establish production freshness,
telemetry-to-metadata coverage, or complete source-to-mart
reconciliation.

Historical development test results must not be represented as
current production test results.

## 9. Additional Validation Requirements

The following checks should be considered for future dbt test coverage,
subject to review and approval by the dbt/model owner:

- [ ] Telemetry-to-metadata coverage test for expected operational
      containers.
- [ ] Freshness test for telemetry, metadata, and spoilage mart.
- [ ] Explicit test for duplicate or tied latest metadata timestamps.
- [ ] Test for required mart output fields and valid status values.
- [ ] Test for consistency between latest eligible staging readings
      and mart output.
- [ ] Explicit review/test of assumption-based and incomplete-coverage
      output.
- [ ] Null checks for humidity reference bounds.
- [ ] Review of product-stage matching requirements.

This checklist documents proposed validation requirements; it does
not claim that new dbt tests have been implemented.

## 10. Final Validation Sign-off

| Area | Result | Evidence / Owner |
|---|---|---|
| Production refresh | Pending | |
| Raw-to-staging reconciliation | Pending | |
| Metadata coverage | Pending | |
| Mart uniqueness and coverage | Pending | |
| Null and calculation checks | Pending | |
| Freshness | Pending | |
| Source-to-mart consistency | Pending | |
| Model assumptions | Pending | |
| Production dbt tests | Pending | |
| Dashboard revalidation | Pending | |
| Publication approval | Pending | |

Allowed results: PASS, FAIL, BLOCKED, NOT RUN.

Do not mark a check PASS without supporting evidence.

## Current Baseline — 30 November 2026

The previous read-only investigation recorded:

- Raw telemetry: 113 rows.
- Staging telemetry: 112 rows.
- One duplicate raw event ID; staging retained the latest ingested copy.
- Eight telemetry containers, with metadata for only one.
- All five operational containers lacked matching metadata.
- Production spoilage mart: one row for `TEST_SPOILAGE_001`.
- The only mart row was synthetic, assumption-based, and marked
  `INCOMPLETE_COVERAGE`.
- Operational telemetry for CONT001–CONT005 ended on November 13.
- The latest telemetry event on November 24 was synthetic test data.
- Production refresh owner and schedule were not confirmed.

These values are a historical baseline, not current validation results.
Re-query production after an approved refresh before updating the
sign-off table.

## Safety and Publication Status

- Production refresh: Not performed by this checklist.
- Production data changes: None.
- Shared dbt model changes: None.
- Dashboard 10: Keep Draft.
- Publication: Requires explicit validation and team approval.
