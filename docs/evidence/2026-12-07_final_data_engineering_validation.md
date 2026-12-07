# AtmoSync – Final Data Engineering Validation Report

**Date:** 7 December 2026
**Author:** Manash Mandal
**Role:** Data Engineer – PostgreSQL, Snowflake, dbt and SQL Developer
**Branch:** manash

## 1. Objective

Complete the final validation of the AtmoSync data engineering pipeline, verify spoilage risk calculations, evaluate anomaly handling, confirm database security and assess operational arbitrage readiness.

## 2. Pipeline Architecture

Python IoT Simulator → Apache Kafka → Python Ingestion → Supabase PostgreSQL → dbt → Apache Superset

The core pipeline was migrated from Snowflake to PostgreSQL following the expiration of the Snowflake trial.

## 3. Database Validation

| Dataset | Records |
|---|---:|
| Container metadata | 5 |
| Product spoilage reference | 20 |
| Monthly commodity prices | 50,518 |
| Live container telemetry | 25 |
| Container latest mart | 5 |
| Spoilage risk mart | 5 |
| Product price status mart | 21 |

The core datasets and analytical marts were successfully populated and verified.

## 4. Live Anomaly Simulation

An isolated Kafka topic was used to validate sustained temperature and humidity anomalies without modifying the shared telemetry dataset.

- Total telemetry events: 400
- Unique event IDs: 400
- Simulated containers: 5
- Events per container: 80
- Target container: CONT001
- Product: Apple
- Injected temperature: 9°C
- Injected humidity: 75%
- Configured fault duration: 330 seconds
- Temperature readings above the recommended maximum: 66

Warning generation, critical escalation and recovery were observed for both temperature and humidity anomalies.

The simulator timing issue was corrected locally for the isolated validation run. Integration of that correction into the simulator developer's branch requires coordination.

## 5. Spoilage Risk Calculation

The spoilage model estimates remaining shelf life using product reference values and cumulative temperature exposure.

Aging factor:

2^(temperature excess / 10)

Temperature excess:

Maximum of actual temperature minus recommended maximum temperature, or zero.

Risk classifications:

- NORMAL: Remaining shelf life above 50%.
- WARNING: Remaining shelf life above 25% and up to 50%.
- HIGH_RISK: Remaining shelf life at or below 25%.

The model is assumption-based and is not a scientifically calibrated spoilage prediction system.

## 6. Floating-Point Precision Correction

Boundary testing identified floating-point precision differences at the 25% and 50% thresholds.

The percentage calculation was corrected by rounding to eight decimal places before risk classification.

The existing double precision output type was retained to maintain BI compatibility.

Results:

- 50% remaining shelf life: WARNING
- 25% remaining shelf life: HIGH_RISK

The corrected model was successfully rebuilt in PostgreSQL.

## 7. Synthetic Spoilage Validation

The following scenarios were validated:

- Normal temperature exposure
- Elevated temperature exposure
- Missing temperature readings
- Missing humidity readings
- Long telemetry gaps
- Insufficient readings
- Temperature recovery
- Risk classification boundaries
- Remaining shelf-life calculations

Total checks: 16
Passed: 16
Failed: 0

## 8. Live Simulation Spoilage Validation

The 400 recorded simulation events were replayed locally through the spoilage calculation model.

Apple fault versus normal-temperature baseline:

| Metric | Result |
|---|---:|
| Actual cumulative aged hours | 0.1493903723 |
| Baseline aged hours | 0.1110007494 |
| Additional aging hours | 0.0383896228 |
| Additional aging seconds | 138.20 |
| Estimated aging increase | 34.59% |
| Actual remaining shelf life | 719.8506096277 hours |
| Baseline remaining shelf life | 719.8889992506 hours |

The injected temperature anomaly increased estimated aging and reduced estimated remaining shelf life.

Total validation checks: 10
Passed: 10
Failed: 0

All five containers remained within the NORMAL shelf-life risk category because the simulated exposure duration was short relative to their initial reference shelf lives.

## 9. Automated Testing Summary

| Test category | Passed | Failed |
|---|---:|---:|
| PostgreSQL ingestion tests | 33 | 0 |
| Database security tests | 28 | 0 |
| Simulator anomaly tests | 135 | 0 |
| Simulator regression tests | 39 | 0 |
| Synthetic spoilage checks | 16 | 0 |
| Live simulation spoilage checks | 10 | 0 |
| Core dbt data tests | 50 | 0 |

Some test categories may overlap and should not be interpreted as a count of unique tests.

Twelve additional dbt tests remain deferred because their corresponding raw datasets are empty.

## 10. BI Schema Compatibility

| Mart | Columns | Records |
|---|---:|---:|
| mart_container_latest | 13 | 5 |
| mart_product_price_status | 7 | 21 |
| mart_spoilage_risk | 16 | 5 |

The expected mart column counts were preserved following the spoilage precision correction.

## 11. Database Security

The BI reader service account has SELECT access to all three analytical marts.

Write permissions are restricted.

The loader, transformation and BI reader roles remain separated according to their responsibilities.

Database credentials are maintained in ignored local environment files.

## 12. Commodity Price Coverage

- Total reference products: 20
- Products with direct commodity price matches: 2
- Products without matching price data: 18

| Commodity benchmark | USD/kg |
|---|---:|
| Banana - Europe | 1.10 |
| Banana - US | 1.18 |
| Orange | 0.75 |

Latest available benchmark month: October 2026.

These monthly benchmark prices must not be treated as verified local market selling prices.

## 13. Arbitrage Readiness and Blockers

Operational arbitrage implementation remains deferred because:

- Local market price records are unavailable.
- Route information records are unavailable in PostgreSQL.
- Verified transportation costs are unavailable.
- Candidate market coordinates are unavailable.
- Eighteen reference products lack direct commodity price matches.

No artificial market prices or transportation costs were inserted into the shared database.

The proposed arbitrage design and validation requirements are documented for future implementation.

## 14. Evidence and Reproducibility

Validation evidence is maintained in:

- docs/evidence/
- docs/screenshots/2026-12-07/
- docs/validation/

Validation scripts:

- validate_spoilage_risk.py
- validate_live_spoilage.py

Supporting evidence includes anomaly simulation logs, automated test results, precision investigations, PostgreSQL validation results, schema compatibility checks and database permission screenshots.

## 15. Remaining Limitations

- Operational arbitrage implementation requires additional datasets and team approval.
- Historical sensor and household fridge dataset migration remains deferred.
- Twelve historical dataset dbt tests remain unexecuted.
- Automatic dbt refresh requires further integration.
- Spoilage calculations use provisional temperature-based assumptions.
- Live simulation uses synthetic sensor readings rather than physical IoT measurements.
- The simulator timing correction requires integration into the simulator developer's branch.
- Final Superset dashboard validation requires BI developer confirmation.
- Final branch integration requires team lead review.

## 16. Conclusion

The core PostgreSQL data engineering pipeline has been successfully implemented and validated.

Kafka ingestion, database security, duplicate prevention, dbt transformations, anomaly simulation validation, spoilage risk calculations and BI database readiness have been demonstrated.

The current individual data engineering deliverables are ready for final repository submission and team review, subject to the documented limitations.
