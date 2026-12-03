# AtmoSync — Mid-Project Review Demonstration and Evidence Index

**Prepared by:** Lav Kumar
**Review status:** Completed
**Date:** 3 December 2026

---

## 1. Review Presentation

The mid-project review presentation already exists:

`AtmoSync_Mid_Project_Review_Group_3_Completed_Work.pptx`

Use the final version actually presented. If a different deck was used, replace this reference with its correct filename or repository location.

---

## 2. Architecture Demonstration Sequence

The following sequence describes the intended technical flow. Demonstration evidence should be attached for each step.

| Step | Component | Demonstration | Evidence location |
|---|---|---|---|
| 1 | Python simulator | Generate a synthetic telemetry event | simulator/ |
| 2 | Kafka producer | Publish the event to the telemetry topic | kafka/ |
| 3 | Kafka consumer | Consume and validate the event | kafka/ |
| 4 | Snowflake RAW | Insert and query the event | snowflake/ and approved query output |
| 5 | dbt staging | Run telemetry staging model | dbt/models/staging/ |
| 6 | dbt tests | Show telemetry and product-reference test results | dbt/tests/ and test output |
| 7 | Superset | Show dashboard and filters, if available | Screenshot evidence to be supplied by Ankush |
| 8 | Alerts | Show warning, critical and recovery test evidence, if available | Alert evidence to be supplied by Ankush |

A single test event has been verified through Kafka and Snowflake. Do not describe this as a continuous production demonstration.

---

## 3. Technical Evidence Register

| Evidence | Recorded result | Source |
|---|---|---|
| Kafka telemetry topic | container_sensor_telemetry | Kafka configuration |
| Kafka-to-Snowflake test | One event inserted and independently queried | Integration test record |
| Telemetry dbt tests | 9/9 passed | stg_container_telemetry.yml |
| Product-reference rows | 20 loaded | Snowflake RAW validation |
| Product-reference dbt tests | 13/13 passed | stg_product_spoilage_reference.yml |
| Sensor data audit | Nine raw sensor files compared with aligned preprocessed files | docs/data_quality_audit.md |
| Route evidence | CONT001 sourced OSRM route; CONT002–CONT005 illustrative | data/routes/ and docs/route_location_integration_status.md |

---

## 4. Dataset Source and Usage Evidence

| Dataset | Repository path | Evidence / limitation |
|---|---|---|
| Raw sensor archive | data/raw/sensor_data/Raw.zip | Nine sensor files; preserve raw source |
| Preprocessed sensor archive | data/raw/sensor_data/Preprocessed.zip | Aligned timeline; preprocessing methodology not fully verified |
| Sensor overview | data/raw/sensor_data/overview.csv | Summary values require reconciliation |
| Household cold-chain archive | data/raw/household_cold_chain/dataverse_files.zip | Bangkok household refrigerators; not shipping-container data |
| World Bank Pink Sheet | data/raw/commodity_prices/CMO-Historical-Data-Monthly.xlsx | Global historical benchmark prices, not local buyer offers |
| Product reference | data/reference/product_spoilage_reference_backup.csv | Provisional values; canonical status and flagged values need confirmation |

License and redistribution checks must be retained in the dataset source register. Do not infer permission to redistribute from the presence of a file in the repository.

---

## 5. Dashboard Screenshot Register

No dashboard screenshot was confirmed in the project files reviewed for this index.

Ask Ankush to provide and verify:

- [ ] Superset home/dashboard overview.
- [ ] Temperature and humidity trend charts.
- [ ] Container or sensor filters.
- [ ] Excursion/risk view.
- [ ] Commodity trend chart with benchmark source label.
- [ ] Data completeness or sensor availability indicator.
- [ ] Alert configuration or test evidence.

Add the actual screenshot filenames and dates here after receiving them. Do not use wireframes as proof of a functional dashboard.

---

## 6. Review Feedback Evidence

- [ ] Final review deck used.
- [ ] Reviewer comments or meeting notes.
- [ ] Decisions and approvals.
- [ ] GitHub Issues created from confirmed feedback.
- [ ] Owners and deadlines assigned.

**Evidence status:** Technical evidence is partially documented. Dashboard screenshots and actual reviewer feedback remain to be attached.

---

## 7. GitHub Technical Follow-up Issue Register

The following GitHub Issues were created during the Day 22 post-review follow-up on 3 December 2026.

| Action ID | GitHub Issue | Description | Owner(s) | Priority |
|---|---|---|---|---|
| INT-01 | [#31](https://github.com/lavk7766/AtmoSync---Micro-Climate-Arbitrage-Analytics/issues/31) | Telemetry-to-container metadata matching | Manash, Aditya | High |
| INT-02 | [#32](https://github.com/lavk7766/AtmoSync---Micro-Climate-Arbitrage-Analytics/issues/32) | Container and route metadata schemas | Lav, Manash, Aditya | High |
| INT-03 | [#33](https://github.com/lavk7766/AtmoSync---Micro-Climate-Arbitrage-Analytics/issues/33) | Route source classification | Aditya, Lav | High |
| INT-04 | [#34](https://github.com/lavk7766/AtmoSync---Micro-Climate-Arbitrage-Analytics/issues/34) | Duplicate event_id handling | Aditya, Manash | High |
| INT-05 | [#35](https://github.com/lavk7766/AtmoSync---Micro-Climate-Arbitrage-Analytics/issues/35) | Secure Snowflake access for Aditya | Lav, Manash | High |
| INT-06 | [#36](https://github.com/lavk7766/AtmoSync---Micro-Climate-Arbitrage-Analytics/issues/36) | Kafka-to-Snowflake reconciliation | Aditya, Manash | High |
| INT-07 | [#37](https://github.com/lavk7766/AtmoSync---Micro-Climate-Arbitrage-Analytics/issues/37) | Telemetry dbt staging model | Manash | High |
| INT-08 | [#38](https://github.com/lavk7766/AtmoSync---Micro-Climate-Arbitrage-Analytics/issues/38) | Superset connection and dashboard evidence | Ankush | High |
| INT-09 | [#39](https://github.com/lavk7766/AtmoSync---Micro-Climate-Arbitrage-Analytics/issues/39) | Dashboard KPI, filter and alert validation | Ankush | Medium |
| INT-10 | [#40](https://github.com/lavk7766/AtmoSync---Micro-Climate-Arbitrage-Analytics/issues/40) | Local buyer-offer and transport-cost requirements | Lav, Manash | Medium |
| INT-11 | [#41](https://github.com/lavk7766/AtmoSync---Micro-Climate-Arbitrage-Analytics/issues/41) | Product reference validation | Lav, Manash | Medium |
| INT-12 | [#42](https://github.com/lavk7766/AtmoSync---Micro-Climate-Arbitrage-Analytics/issues/42) | Dataset licensing and redistribution | Lav | Medium |

**Issue status:** All 12 issues were created successfully. Creation does not mean the underlying technical work is complete.
