# AtmoSync – Supabase Migration Readiness and Integration Status

**Date:** 5 December 2026
**Prepared by:** Lav Kumar
**Role:** Project Coordinator, Documentation and Integration Manager
**Project:** AtmoSync – Micro-Climate Arbitrage Analytics

## 1. Purpose

This document records the team's decision to move from Snowflake to a PostgreSQL-based alternative, the status of the migration as of 5 December 2026, the available alert-validation evidence, and the integration activities that remain.

The purpose is to maintain a clear distinction between completed local validation, proposed architecture, and work that is still pending.

## 2. Background and Migration Decision

The team's Snowflake free-trial access expired, preventing further live warehouse validation through the existing account.

The team discussed PostgreSQL as an alternative. Supabase was proposed as a cloud-hosted PostgreSQL option, and the project coordinator agreed that the team could proceed with the option considered suitable by the data engineering member.

The migration is not yet complete. In the team's 5 December discussion, Manash confirmed that the new ingestion pipeline had been implemented and tested, but the complete migration from Snowflake to PostgreSQL was still pending.

## 3. Current Status as of 5 December

| Area | Current status | Notes |
|---|---|---|
| Snowflake access | Blocked | Free-trial access expired |
| PostgreSQL/Supabase direction | Agreed in team discussion | Final migration and configuration remain pending |
| New ingestion pipeline | Reported implemented and tested by Manash | Full migration is not complete |
| Alert lifecycle analytics | Locally validated by Manash | DuckDB-based validation; not live Supabase validation |
| Superset alert configuration audit | Read-only audit reported by Ankush | Eight active alert configurations reviewed |
| Superset alert changes | Not performed in the reported audit | No alert settings were changed or saved |
| Complete Snowflake-to-PostgreSQL migration | Pending | Confirm completion with implementation evidence |

## 4. Alert Analytics Validation Evidence

Manash's branch contains the alert lifecycle and recovery analytics review and supporting validation evidence.

The validation output identifies the following alert episode history:

| Container | Parameter | Episode status | Event count | Notifications | Duration (seconds) |
|---|---|---|---:|---:|---:|
| CONT001 | temperature_c | RECOVERED | 3 | 2 | 10 |
| CONT002 | temperature_c | ACTIVE | 2 | 1 | 5 |
| CONT003 | humidity_pct | RECOVERED | 2 | 2 | 5 |

The active-alert output identifies CONT002 temperature as ONGOING, with a recorded duration of 5 seconds.

### Automated validation results

The validation report records:

1. Duplicate removal: expected 7, actual 7.
2. Independent alert episodes: expected 3, actual 3.
3. Active alert count: expected 1, actual 1.
4. Recovered alert count: expected 2, actual 2.
5. CONT001 recovery duration: expected 10, actual 10.
6. CONT002 duplicate-free event count: expected 2, actual 2.
7. Total required notifications: expected 5, actual 5.

**Reported result: 7 checks passed, 0 failed.**

These results are local DuckDB validation evidence. They must not be described as successful live PostgreSQL, Supabase, or production warehouse validation.

## 5. Superset Alert Audit Status

The team update reported a read-only audit of eight active Superset alert configurations by Ankush.

The audit covered source relations, trigger thresholds, schedules, notification recipients, dashboard attachments, and execution history.

The reported scope did not include changing or saving alert settings, running SQL tests, or testing email delivery. Dashboard 10 was reported as Draft.

Further validation is therefore required before claiming that the dashboard and alert delivery workflow is fully verified.

## 6. Remaining Integration Work

The following activities should be tracked before considering the migration and integration complete:

- Confirm the Supabase project and authorized database access.
- Document the PostgreSQL connection configuration without committing credentials.
- Confirm the target PostgreSQL schemas and table definitions.
- Review the new ingestion pipeline and its destination, configuration, and error handling.
- Identify which Snowflake-specific scripts, loaders, and transformations require replacement or adaptation.
- Verify compatibility of the transformation workflow with the PostgreSQL target.
- Reconcile source and destination record counts after migration.
- Validate duplicate-event handling and alert episode history against the PostgreSQL destination.
- Configure and verify the Superset connection to the approved database.
- Validate dashboard KPIs, filters, alert schedules, recipients, and notification delivery.
- Record test outputs and screenshots as evidence after each validation activity.

These are follow-up tasks, not claims that the activities have already been completed.

## 7. Coordination and Documentation Contribution

As Project Coordinator and Documentation and Integration Manager, my contribution is to:

- Record the team's database migration decision and its current status.
- Maintain a clear distinction between completed work and pending work.
- Review evidence shared by team members and preserve its reported limitations.
- Coordinate follow-up on database access, ingestion, transformation, and dashboard integration.
- Track blockers and ensure that validation evidence is documented.
- Maintain project documentation and communicate progress to the team.

This document records coordination and integration status. It does not claim ownership of Manash's ingestion or alert analytics implementation, or Ankush's Superset audit.

## 8. Evidence and Traceability

The following team artifacts were identified on the fetched `origin/manash` branch at commit `db9926178f85c83921a1fc163c6d669f2ae5070c`:

- `docs/design/2026-12-04_alert_analytics_review.md`
- `docs/evidence/2026-12-04_alert_validation.py`
- `docs/evidence/2026-12-04_alert_validation.txt`
- `docs/evidence/2026-12-04_alert_edge_cases.py`
- `docs/evidence/2026-12-04_alert_edge_cases.txt`

The validation text reports seven automated checks passing with zero failures. The branch was fetched for review; this document does not imply that the branch has been merged.

## 9. Completion Criteria

The migration and integration should only be marked complete after the team has evidence for:

1. Authorized PostgreSQL/Supabase access.
2. Successful ingestion into the target database.
3. Verified schema and data reconciliation.
4. Successful alert lifecycle and recovery validation against the target database.
5. Successful Superset database connection and dashboard checks.
6. Verified notification delivery, where applicable.
7. Updated documentation and team review of the final evidence.

## 10. Status Summary

As of 5 December 2026, the team has agreed on the PostgreSQL/Supabase direction, and a new ingestion pipeline and local alert-validation work have been reported by the data engineering member. The complete migration from Snowflake remains pending.

The next integration priority is to verify the target database setup and ingestion destination, then complete data reconciliation and dashboard validation with documented evidence.
