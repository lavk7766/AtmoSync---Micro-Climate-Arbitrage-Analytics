# Sensor Metric Definitions Review

**Project:** AtmoSync – Micro-Climate Arbitrage Analytics  
**Review owner:** Lav Kumar, Project Coordinator  
**Review date:** 26 November 2026  
**Status:** Definitions proposed; team confirmation pending

## Existing evidence reviewed

- `docs/data_quality_audit.md` reports sensor missing-row counts and identified intervals.
- `docs/dataset/missing_data_policy.md` requires missing measurements, timestamp gaps, and before/after quality counts to be recorded.
- `docs/integration/integration_plan.md` requires documented metric definitions and consistent timestamp handling.

These documents do not establish approved excursion thresholds, metric formulas, timezone handling, or aggregation windows.

## Proposed metric definitions

### Excursion count

Count distinct periods in which a valid observed measurement is outside the applicable, approved product-specific threshold.

A period ends when the measurement returns within the approved range or when the data continuity rule declares a break. Thresholds and the continuity rule require confirmation before this metric can be operationalized.

### Excursion duration

For each excursion, measure elapsed time from its first qualifying observation to its end, using the agreed timestamp and continuity rules.

Do not infer excursion duration across an unresolved data gap. The handling of an excursion that begins or ends at a gap or reporting-window boundary requires confirmation.

### Maximum deviation

For each excursion, report the greatest observed distance beyond the applicable approved threshold. For a range, calculate the distance beyond the exceeded upper or lower bound.

The reference threshold, units, and whether results are reported per excursion or per aggregation window require confirmation.

### Data completeness

Proposed formula:

`Completeness (%) = valid expected observations received / expected observations × 100`

The expected sampling cadence, validity criteria, treatment of duplicate or invalid records, and reporting window must be agreed before calculating this metric. Missing intervals must not be counted as observed readings.

## Timestamp, timezone, and aggregation decisions pending

- Confirm the timezone or offset represented by source timestamps.
- Confirm the timezone used for reporting and dashboard display.
- Confirm the expected sampling cadence for each source or sensor.
- Confirm the aggregation window and its boundary convention.
- Confirm how missing intervals and partial windows affect excursion and completeness metrics.
- Confirm the data-continuity rule used to separate excursions.

## Decision

This record captures proposed definitions for review. It does not approve product thresholds, timestamp assumptions, aggregation windows, or operational metric calculations. Confirm these decisions with the responsible team members and record the approval before using the metrics in dashboards or alerts.
