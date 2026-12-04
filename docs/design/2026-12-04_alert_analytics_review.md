# AtmoSync Alert Lifecycle and Recovery Analytics Review

Date: 2026-12-04
Author: Manash Mandal
Role: Data Engineer
Branch: manash

## 1. Objective

Review the alert lifecycle and temperature anomaly implementation
and propose warehouse integration for alert analytics.

## 2. Existing Implementation

Reviewed the simulator implementation for:

- NEW, ONGOING and RECOVERED alert transitions.
- Product-specific temperature and humidity limits.
- Sustained temperature anomaly detection.
- Recovery hysteresis.
- Telemetry gap detection.
- Configurable rate-of-change monitoring.

## 3. Integration Gap

The reviewed simulator generates alert records locally but
publishes the original telemetry event to Kafka without
explicitly publishing the generated alert records.

The existing stg_container_telemetry model extracts sensor
readings and removes duplicate telemetry event IDs.

The mart_container_latest model selects the latest reading
for each container.

No dedicated alert-related SQL model filenames were found
in the current local dbt models directory.

## 4. Proposed Architecture

- Kafka topic: container_alert_events
- Snowflake table: RAW_CONTAINER_ALERT_EVENTS
- dbt staging: stg_container_alert_events
- dbt mart: mart_container_alert_history
- dbt mart: mart_container_active_alerts
- Superset alert monitoring dashboard

This architecture is proposed and requires team approval.

## 5. Proposed Data Contract

Recommended fields:

- alert_event_id
- episode_id
- source_event_id
- container_id
- parameter
- alert_type
- status
- severity
- condition
- event_ts
- first_seen_at
- last_seen_at
- recovered_at
- observed_value
- recommended_min
- recommended_max
- notification_required
- recovery_reason
- interruption_reason
- simulator_run_id

Stable identifiers are recommended for replay-safe ingestion,
deduplication and historical episode tracking.

## 6. Local Validation Environment

The Snowflake free trial expired on 4 December 2026.

DuckDB 2.0.1 was installed in the local Python virtual
environment for temporary SQL prototype validation.

All validation records were synthetic.

No production Snowflake tables or dbt models were modified.

## 7. Alert History Validation

- Total raw records: 8
- Unique alert records: 7
- Duplicate records: 1
- Total containers: 3
- Alert episodes: 3
- Active alert episodes: 1
- Recovered alert episodes: 2
- Required notifications: 5

CONT001 recovery duration: 10 seconds.
CONT002 recorded active duration: 5 seconds.
CONT003 recovery duration: 5 seconds.

Automated checks: 7 passed, 0 failed.

## 8. Sensor Edge Case Validation

- Missing temperature: UNKNOWN_SENSOR
- Long telemetry gap: INTERRUPTED
- Hysteresis boundary: ACTIVE
- Valid recovery: RECOVERED
- Ongoing breach: ACTIVE
- Normal reading: NORMAL

Automated checks: 6 passed, 0 failed.

## 9. Combined Validation Results

Total automated checks: 13
Passed: 13
Failed: 0

## 10. Design Considerations

Missing sensor readings must not be interpreted as recovery.

Telemetry gaps must not be counted as confirmed continuous
abnormal exposure.

The simulator anomaly continuity gap defaults to 10 seconds.
The spoilage exposure prototype uses a 15-second interval limit.

These thresholds serve different purposes and require team review.

Threshold alerts, sustained anomalies and data-quality events
should remain distinguishable.

An interrupted sustained anomaly does not automatically mean
that the threshold alert has recovered.

## 11. Validation Limitations

DuckDB validation does not establish Snowflake compatibility
or end-to-end Kafka integration.

Only identical duplicate alert records were tested.
Conflicting records sharing an event ID require further handling.

The edge-case prototype covers high-temperature alert scenarios.
Low-temperature recovery, stale alerts, multiple parameters,
restart persistence and out-of-order events remain pending.

Recorded duration does not guarantee continuous abnormal exposure.

Notification counts represent notification requirements,
not confirmed notification delivery.

## 12. Validation Evidence

- docs/evidence/2026-12-04_alert_validation.py
- docs/evidence/2026-12-04_alert_validation.txt
- docs/evidence/2026-12-04_alert_edge_cases.py
- docs/evidence/2026-12-04_alert_edge_cases.txt

## 13. Pending Decisions and Blockers

- Restore authorized Snowflake access.
- Confirm alert publishing contract with Aditya.
- Obtain architecture approval from the team lead.
- Confirm dashboard requirements with Ankush.
- Validate data-quality and freshness metric definitions.
- Implement replay-safe alert ingestion after approval.
- Perform live Snowflake and dbt integration testing.

## 14. Conclusion

The alert integration review and local SQL prototype
validation were completed successfully.

All 13 automated local validation checks passed.

Production implementation and live warehouse validation
remain pending team approval and Snowflake access.
