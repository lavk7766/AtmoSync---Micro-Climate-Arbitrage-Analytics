# AtmoSync — Post-Review Action Tracker

**Project:** AtmoSync – Micro-Climate Arbitrage Analytics
**Prepared by:** Lav Kumar
**Review status:** Completed
**Tracker status:** Initial tracker; reviewer feedback and deadlines require confirmation
**Date prepared:** 3 December 2026

---

## 1. Reviewer Feedback

No specific reviewer comments or decisions have been supplied for this record.

| ID | Feedback / decision | Owner | Priority | Due date | Status |
|---|---|---|---|---|---|
| REV-01 | Add actual reviewer feedback after checking meeting notes | Lav Kumar | High | To confirm | Awaiting input |
| REV-02 | Record reviewer decisions and approvals | Lav Kumar | High | To confirm | Awaiting input |
| REV-03 | Convert confirmed feedback into GitHub Issues | Lav Kumar | High | After feedback capture | Pending |

Do not treat this section as evidence that reviewers raised these specific issues. These are documentation actions.

---

## 2. Technical Follow-up Actions

| ID | Action | GitHub Issue | Owner(s) | Priority | Status |
|---|---|---|---|---|---|
| INT-01 | Resolve telemetry-to-container metadata matching; 109 of 113 records were reported unmatched | [#31](https://github.com/lavk7766/AtmoSync---Micro-Climate-Arbitrage-Analytics/issues/31) | Manash + Aditya | High | Pending |
| INT-02 | Review and agree container and route metadata schemas | [#32](https://github.com/lavk7766/AtmoSync---Micro-Climate-Arbitrage-Analytics/issues/32) | Lav + Manash + Aditya | High | Pending |
| INT-03 | Confirm route source classifications and distinguish sourced from illustrative routes | [#33](https://github.com/lavk7766/AtmoSync---Micro-Climate-Arbitrage-Analytics/issues/33) | Aditya + Lav | High | Pending |
| INT-04 | Agree duplicate event_id handling across different Kafka offsets | [#34](https://github.com/lavk7766/AtmoSync---Micro-Climate-Arbitrage-Analytics/issues/34) | Aditya + Manash | High | Pending |
| INT-05 | Arrange secure Snowflake access or approved execution arrangement for Aditya | [#35](https://github.com/lavk7766/AtmoSync---Micro-Climate-Arbitrage-Analytics/issues/35) | Lav + Manash | High | Pending |
| INT-06 | Complete dry-run, live insertion, row-count reconciliation and duplicate-handling tests | [#36](https://github.com/lavk7766/AtmoSync---Micro-Climate-Arbitrage-Analytics/issues/36) | Aditya + Manash | High | Blocked on access and duplicate policy |
| INT-07 | Reconcile the reported main-branch telemetry staging model issue | [#37](https://github.com/lavk7766/AtmoSync---Micro-Climate-Arbitrage-Analytics/issues/37) | Manash | High | Pending |
| INT-08 | Confirm Superset-to-Snowflake connection and provide dashboard screenshots | [#38](https://github.com/lavk7766/AtmoSync---Micro-Climate-Arbitrage-Analytics/issues/38) | Ankush | High | Awaiting evidence |
| INT-09 | Validate dashboard filters, KPI labels, source labels and alert behaviour | [#39](https://github.com/lavk7766/AtmoSync---Micro-Climate-Arbitrage-Analytics/issues/39) | Ankush | Medium | Pending |
| INT-10 | Complete local buyer-offer and transport-cost input requirements | [#40](https://github.com/lavk7766/AtmoSync---Micro-Climate-Arbitrage-Analytics/issues/40) | Lav + Manash | Medium | Pending |
| INT-11 | Confirm product-reference canonical file and flagged values | [#41](https://github.com/lavk7766/AtmoSync---Micro-Climate-Arbitrage-Analytics/issues/41) | Lav + Manash | Medium | Pending |
| INT-12 | Verify dataset license and redistribution notes | [#42](https://github.com/lavk7766/AtmoSync---Micro-Climate-Arbitrage-Analytics/issues/42) | Lav | Medium | Pending confirmation |

---

## 3. Evidence Collection Checklist

- [ ] Final presentation used during the review.
- [ ] Review meeting notes or reviewer feedback.
- [ ] Kafka normal-event demonstration evidence.
- [ ] Kafka excursion-event demonstration evidence.
- [ ] Kafka producer/consumer message evidence.
- [ ] Snowflake RAW query result.
- [ ] Snowflake/dbt model lineage evidence.
- [ ] Telemetry dbt test output (9/9).
- [ ] Product-reference dbt test output (13/13).
- [ ] Row-count reconciliation evidence.
- [ ] Superset dashboard screenshots.
- [ ] Superset filter and KPI evidence.
- [ ] Alert test evidence.
- [ ] Route/container integration evidence.
- [ ] GitHub Issues and PR references for outstanding actions.

Only mark an item complete when its evidence is available and reviewed.

---

## 4. Ownership

| Member | Primary follow-up responsibility |
|---|---|
| Lav Kumar | Capture review feedback, maintain tracker, coordinate decisions, documentation and integration dependencies |
| Aditya Singh Bisht | Simulator/Kafka validation, schema behaviour, duplicate-event tests and route simulation evidence |
| Manash Mandal | Snowflake access coordination, RAW ingestion, metadata schemas, dbt reconciliation and data-quality validation |
| ANKUSH PAL | Superset connection, dashboard screenshots, filters, KPI display and alert evidence |

---

## 5. Completion Criteria

The post-review action tracker can be closed when:

1. Actual reviewer feedback and decisions are recorded.
2. Confirmed actions have owners and agreed due dates.
3. Technical blockers are resolved or formally accepted as limitations.
4. Evidence links are attached to the relevant GitHub Issues or documentation.
5. Outstanding work is transferred into the final project plan.

**Status:** Initial tracker prepared. No reviewer feedback or technical action is marked complete solely because it appears in this document.

---

## 6. GitHub Issue References

The following GitHub Issues track the technical actions listed above.

| Action ID | GitHub Issue |
|---|---|
| INT-01 | [#31](https://github.com/lavk7766/AtmoSync---Micro-Climate-Arbitrage-Analytics/issues/31) |
| INT-02 | [#32](https://github.com/lavk7766/AtmoSync---Micro-Climate-Arbitrage-Analytics/issues/32) |
| INT-03 | [#33](https://github.com/lavk7766/AtmoSync---Micro-Climate-Arbitrage-Analytics/issues/33) |
| INT-04 | [#34](https://github.com/lavk7766/AtmoSync---Micro-Climate-Arbitrage-Analytics/issues/34) |
| INT-05 | [#35](https://github.com/lavk7766/AtmoSync---Micro-Climate-Arbitrage-Analytics/issues/35) |
| INT-06 | [#36](https://github.com/lavk7766/AtmoSync---Micro-Climate-Arbitrage-Analytics/issues/36) |
| INT-07 | [#37](https://github.com/lavk7766/AtmoSync---Micro-Climate-Arbitrage-Analytics/issues/37) |
| INT-08 | [#38](https://github.com/lavk7766/AtmoSync---Micro-Climate-Arbitrage-Analytics/issues/38) |
| INT-09 | [#39](https://github.com/lavk7766/AtmoSync---Micro-Climate-Arbitrage-Analytics/issues/39) |
| INT-10 | [#40](https://github.com/lavk7766/AtmoSync---Micro-Climate-Arbitrage-Analytics/issues/40) |
| INT-11 | [#41](https://github.com/lavk7766/AtmoSync---Micro-Climate-Arbitrage-Analytics/issues/41) |
| INT-12 | [#42](https://github.com/lavk7766/AtmoSync---Micro-Climate-Arbitrage-Analytics/issues/42) |

All 12 technical actions have GitHub tracking references. Their completion status remains governed by the evidence and acceptance criteria in each issue.
