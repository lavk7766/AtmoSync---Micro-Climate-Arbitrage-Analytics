# AtmoSync — Automatic Telemetry Mart Refresh Validation

**Date:** 10 December 2026
**Prepared by:** Manash Mandal
**Role:** Data Engineer
**Database:** Supabase PostgreSQL
**Branch:** manash

## 1. Objective

Implement and validate an automated dbt refresh mechanism to support near-real-time telemetry monitoring in the AtmoSync analytics dashboard.

## 2. Implementation

Created the following Python scripts:

- `ingestion/refresh_telemetry_marts.py`
- `ingestion/test_refresh_telemetry_marts.py`

The refresh mechanism uses the existing PostgreSQL dbt runner and refreshes only the following telemetry models:

- `mart_container_latest`
- `mart_spoilage_risk`

Commodity price models are excluded because their source data is monthly.

## 3. Configuration

- Default refresh waiting interval: 60 seconds
- Minimum waiting interval: 30 seconds
- Default refresh cycles: 3
- Unlimited execution option: 0 cycles
- Refresh timeout: 300 seconds

The waiting interval begins after each refresh completes.

## 4. Safety Mechanisms

- Windows file locking to prevent duplicate local refresh instances.
- Process-tree termination using Windows taskkill.
- Timeout handling.
- Keyboard interruption handling.
- Separate successful, failed and interrupted cycle counters.
- Refresh loop termination when process cleanup cannot be confirmed.
- Git exclusion of runtime lock files.
- Reuse of the existing restricted PostgreSQL dbt service account.

## 5. Automated Testing

The updated automated test suite completed successfully.

| Metric | Result |
|---|---:|
| Total tests | 15 |
| Passed | 15 |
| Failed | 0 |
| Exit code | 0 |

## 6. Cross-Process Locking Validation

Two independent Python processes attempted to acquire the same test lock.

The first process acquired the lock successfully. The second process was blocked while the first process held the lock.

After the first process released the lock, the second process acquired it successfully.

Result: PASS.

## 7. Process-Tree Cleanup Validation

A controlled test was performed using a parent Python process and a child Python process.

Both processes were running before cleanup and both were confirmed terminated afterward.

Result: PASS.

## 8. Actual PostgreSQL Refresh Validation

Three controlled refresh cycles were executed using the updated script.

| Cycle | Duration | Result |
|---|---:|---|
| 1 | 25.62 seconds | PASS |
| 2 | 22.06 seconds | PASS |
| 3 | 19.90 seconds | PASS |

Average refresh duration: 22.53 seconds.

- Attempted cycles: 3
- Successful refreshes: 3
- Failed refreshes: 0
- Interrupted refreshes: 0
- Refresh lock released: Yes
- Exit code: 0

## 9. Database Integrity

Both telemetry marts contained five records during all three refresh cycles.

The BI permission grant hook executed successfully during each cycle.

Earlier database verification confirmed read access and restricted write access for the BI reader role.

## 10. Validation Evidence

- `2026-12-10_automatic_refresh_tests.txt`
- `2026-12-10_automatic_refresh_safety_tests.txt`
- `2026-12-10_automatic_refresh_live_validation.txt`

Supporting screenshots:

- `automatic_refresh_bi_permissions.png`
- `automatic_refresh_mart_counts.png`
- `telemetry_freshness_baseline.png`

## 11. Current Limitations

- The locking implementation is Windows-specific.
- Local locking does not prevent concurrent dbt execution from other computers.
- Process-tree termination is best-effort.
- Immediate cancellation of server-side PostgreSQL queries has not been validated.
- If process cleanup cannot be confirmed, manual inspection is required before restarting.
- Continuous telemetry ingestion has not yet been validated with automatic refresh.
- Continuous alert ingestion remains pending.
- Superset automatic dashboard refresh requires further integration and validation.
- The system currently supports periodic mart refresh, not true real-time streaming analytics.

## 12. Conclusion

The automatic telemetry mart refresh mechanism has been implemented and successfully validated through automated testing, actual cross-process locking, controlled process-tree termination and three successful PostgreSQL refresh cycles.

The mechanism provides a foundation for near-real-time dashboard monitoring, subject to continuous ingestion and dashboard integration testing.
