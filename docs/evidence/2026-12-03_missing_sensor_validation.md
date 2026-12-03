# Proposed Missing Sensor Handling Validation

Date: 2026-12-03
Author: Manash Mandal
Project: AtmoSync
Role: Snowflake, dbt and SQL Developer

## 1. Objective

Validate proposed corrections for missing temperature
and humidity readings without modifying production
Snowflake tables or existing dbt models.

## 2. Test Environment

Database: ATMOSYNC_TEST_MANASH

Verified RAW tables:
- RAW_CONTAINER_TELEMETRY
- RAW_CONTAINER_METADATA
- PRODUCT_SPOILAGE_REFERENCE

Total telemetry readings: 11
Missing temperature readings: 1
Missing humidity readings: 1

## 3. Previous Issues

The existing spoilage risk model removes missing
temperature readings before calculating intervals.

This incorrectly bridges surrounding readings.

Missing humidity readings are retained but are not
reflected in the data quality classification.

## 4. Proposed Corrections

- Preserve missing temperature readings.
- Check temperature at both interval endpoints.
- Classify intervals adjacent to missing temperature
  readings as unknown exposure.
- Preserve the existing 15-second gap threshold.
- Count missing temperature and humidity separately.
- Flag incomplete sensor coverage.

## 5. Actual Snowflake Validation Results

| Scenario | Readings | Observed seconds | Unknown seconds | Data quality |
|---|---:|---:|---:|---|
| Long gap | 3 | 5 | 20 | INCOMPLETE_COVERAGE |
| Missing humidity | 4 | 15 | 0 | INCOMPLETE_COVERAGE |
| Missing temperature | 4 | 5 | 10 | INCOMPLETE_COVERAGE |

All three scenario results matched expectations.

All 11 readings were preserved.

## 6. Validation Summary

- Missing temperature interval handling: PASS
- Missing humidity detection: PASS
- Long-gap recovery behaviour: PASS
- Data quality classification: PASS

Total validation checks: 4
Passed: 4
Failed: 0

These are manual SQL validation checks, not dbt
test execution results.

## 7. Team Integration Review

Reviewed Aditya's latest commits:
- d39be3d: Alert lifecycle and recovery tracking.
- c3a342d: Application-level Kafka end-to-end test.
- 8b38b02: Python Kafka integration documentation.

Warehouse data quality indicators should complement
the simulator-level alert and recovery functionality.

## 8. Evidence

Reusable SQL:
2026-12-03_missing_sensor_validation.sql

Screenshot:
../screenshots/2026-12-03/data_quality_validation.png

## 9. Limitations and Pending Decisions

The proposed interval policy requires team approval.

The complete spoilage risk calculation, normal
baseline regression and downstream arbitrage
eligibility still require validation.

Missing humidity is flagged separately and does
not invalidate temperature-only exposure calculations.

## 10. Conclusion

The proposed interval classification and missing
sensor detection logic passed isolated SQL validation.

No production tables were modified.
No existing dbt models were changed.
No branches were merged.

Permanent implementation is pending team approval.
