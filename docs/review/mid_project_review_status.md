# AtmoSync — Mid-Project Review Status Report

**Project:** AtmoSync – Micro-Climate Arbitrage Analytics
**Team:** Group 3
**Review status:** Completed
**Report prepared by:** Lav Kumar
**Role:** Project Coordinator, Documentation & Integration Manager
**Reporting date:** 3 December 2026
**Status:** Post-review project status; reviewer feedback details pending confirmation

---

## 1. Executive Summary

The AtmoSync mid-project review has been completed.

The project has established its main technical components and demonstrated an initial telemetry integration path involving the Python simulator, Apache Kafka, Snowflake and dbt.

The available evidence confirms:
- A simulator-generated telemetry event was published to Kafka.
- A test event was consumed and inserted into Snowflake RAW.
- The inserted event was independently queried.
- The telemetry staging model passed 9/9 dbt tests.
- Twenty product-spoilage reference records were loaded into Snowflake.
- The product-reference staging model passed 13/13 dbt tests.

The project is still in development. A single successful event does not establish continuous production reliability. Route/container integration, alternative-market data, alert validation and functional Superset dashboard evidence require further confirmation.

The mid-project review is complete; the remaining work is implementation, validation, feedback tracking and final handover.

---

## 2. Project Objective

AtmoSync monitors environmental conditions associated with simulated shipping containers and aims to identify potential product-spoilage risks.

The proposed solution combines:
- Temperature, humidity and vibration telemetry.
- Container and route information.
- Product-spoilage reference data.
- Commodity-price benchmarks.
- Snowflake and dbt data processing.
- Apache Superset analytics and alerts.
- Alternative-market decision support.

The system is intended to support informed decisions. It must distinguish measured data, simulated data, reference values and estimated commercial outputs.

---

## 3. Architecture and Pipeline Status

### Proposed architecture

Python IoT Simulator
→ Apache Kafka
→ Snowflake RAW
→ dbt staging and downstream models
→ Analytics and data marts
→ Apache Superset dashboards
→ Alerts and decision support

### Evidence-based component status

| Component | Current evidence | Status |
|---|---|---|
| Python simulator | Simulator, event builder, sensor generator, validator and route components present | Implemented components; broader scenario validation pending |
| Kafka | Producer, consumer and topic configuration present; test event published and consumed | Initial integration verified |
| Snowflake RAW | Test event inserted and independently queried | One-event integration verified |
| dbt telemetry staging | STG_CONTAINER_TELEMETRY created; 9/9 tests passed | Verified test result |
| Product reference | 20 records loaded into RAW | Load verified |
| dbt product staging | STG_PRODUCT_SPOILAGE_REFERENCE; 13/13 tests passed | Verified test result |
| Intermediate and marts | Further models and integration remain to be confirmed | Pending |
| Superset | KPI and dashboard requirements documented; finished dashboard evidence not confirmed in reviewed records | Confirmation required |
| Alerts | Alert requirements and design exist; operational behaviour requires validation | Pending validation |
| Alternative-market model | Business logic and assumptions documented | Implementation pending |

### Pipeline limitations

- The Kafka-to-Snowflake evidence confirms a test event, not continuous production-scale ingestion.
- Route and container metadata integration needs reconciliation.
- The recent team review reported 109 of 113 telemetry records without matching container metadata.
- RAW_ROUTE_INFO was reported empty.
- The current main-branch telemetry staging model was reported to contain product-reference logic instead of telemetry logic. This must be checked against the latest branch before further integration.
- Duplicate event_id handling across different Kafka offsets requires an agreed policy.

---

## 4. Team Contributions

The following summarizes the workstreams and evidence available for the review. Member-specific claims should be confirmed with the respective owner before final handover.

### Lav Kumar — Project Coordinator, Documentation & Integration Manager

- Coordinated project activities and daily task allocation.
- Reviewed dataset sources, intended use and data limitations.
- Maintained project documentation and integration status.
- Reviewed sensor data quality and missing-data handling.
- Coordinated telemetry and product-reference integration reviews.
- Documented route/location integration dependencies.
- Prepared the alternative-market business-logic review.
- Coordinated project status and review evidence.

Evidence locations:
- docs/data_quality_audit.md
- docs/dataset/
- docs/route_location_integration_status.md
- docs/alternative_market_business_logic.md
- reports/project_status.md

### Aditya Singh Bisht — Python IoT Simulator & Apache Kafka Developer

- Developed simulator components for event generation and sensor data.
- Added event-building and telemetry validation components.
- Developed Kafka producer, consumer and topic configuration components.
- Published a synthetic telemetry event to the Kafka topic.
- Supported the initial Kafka-to-Snowflake integration test.
- Worked on route and location simulation components.

Evidence locations:
- simulator/
- kafka/
- kafka_client/
- ingestion/
- tests/

The latest team update also reports schema validation, malformed-payload rejection and 33 focused tests passing. These results should be linked to the corresponding branch and test output before final acceptance.

### Manash Mandal — Snowflake, dbt & SQL Data Engineer

- Established Snowflake database and schema structures.
- Defined RAW source structures for telemetry and product-reference data.
- Loaded 20 product-reference records.
- Created telemetry and product-reference staging models.
- Added dbt data-quality tests.
- Supported the initial telemetry ingestion and validation work.
- Reviewed route/container metadata integration.

Evidence locations:
- snowflake/
- dbt/models/staging/
- dbt/tests/
- dbt/models/staging/sources.yml

### ANKUSH PAL — Apache Superset, BI Dashboard & Alerts Developer

- Defined dashboard KPIs and information requirements.
- Identified temperature, humidity, excursion and data-quality indicators.
- Specified commodity trend and source-labelling requirements.
- Designed dashboard and alert requirements.
- Identified filters and measures needed for downstream visualization.

Evidence locations:
- Dashboard and alert implementation evidence to be linked by Ankush.
- Superset screenshots and working dashboard status require confirmation.

A functional Superset-to-Snowflake connection and completed dashboard were not confirmed in the project records reviewed for this report.

---

## 5. Dataset Sources and Usage

| Dataset | Project use | Important limitation |
|---|---|---|
| Raw sensor archive | Historical temperature and humidity observations from nine sensors | Preserve original data; account for missing intervals |
| Preprocessed sensor archive | Aligned sensor timeline for analysis | Preprocessing methodology is not fully established |
| Sensor overview.csv | Sensor coverage and summary information | Validate summary values against original files |
| Household cold-chain archive | Optional comparison of domestic refrigerator conditions | Bangkok household data; not shipping-container telemetry |
| World Bank Pink Sheet workbook | Historical global commodity benchmark trends | Monthly global benchmarks, not local buyer offers |
| Product-spoilage reference CSV | Prototype product temperature, humidity and shelf-life references | Values and canonical file status require confirmation |

### Provenance and licensing notes

- The sensor dataset source and attribution information should be retained in the dataset source register.
- The household cold-chain dataset has DOI: https://doi.org/10.57745/TMWYBQ. Its license and redistribution conditions must be checked before redistribution.
- The World Bank workbook is identified as World Bank Commodity Price Data (The Pink Sheet). Preserve source attribution and check applicable data-use terms before redistribution.
- Product-reference records identify FAO as their source. The cited source and each value still require verification.
- The product-reference file is not yet confirmed as the canonical approved version.

Do not claim that all redistribution permissions have been cleared until the source-specific license checks are recorded.

---

## 6. Data-Quality Results

### Historical sensor data audit

The audit compared nine raw sensor CSV files with aligned preprocessed files.

Verified findings:
- Zero unparsed timestamps after excluding repeated headers.
- Zero duplicate data rows.
- Zero duplicate timestamps.
- Zero missing temperature or humidity values in the cleaned raw records.
- Five sensors have missing intervals in the aligned preprocessed timeline.
- Sensors 02, 06, 07 and 08 have no missing readings in the aligned timeline.

### Missing intervals

| Sensor | Missing rows | Interval |
|---|---:|---|
| SENSOR01 | 966 | 9 Sep 2024, 07:04:15–08:24:40 |
| SENSOR03 | 72,391 | 2 Sep 2024, 09:35:25–6 Sep 2024, 14:07:55 |
| SENSOR04 | 5,667 | 11 Sep 2024, 03:32:45–11:24:55 |
| SENSOR05 | 125,734 | 2 Sep 2024, 09:35:25–9 Sep 2024, 16:13:10 |
| SENSOR09 | 124,135 | 2 Sep 2024, 09:35:25–9 Sep 2024, 13:59:55 |

The audit found that the missing intervals correspond to absent source readings or periods outside a sensor's recorded span.

**Handling rule:** Do not silently impute missing readings. Preserve missing intervals and distinguish source-data gaps from timeline padding.

### Snowflake and dbt validation

| Validation | Result |
|---|---:|
| Telemetry staging tests | 9/9 passed |
| Product-reference staging tests | 13/13 passed |
| Product-reference rows loaded | 20 |
| Initial Kafka-to-Snowflake test events independently verified | 1 |

These results describe the tested models and sample integration. They do not establish production-scale reliability.

Evidence:
- docs/data_quality_audit.md
- dbt/models/staging/stg_container_telemetry.yml
- dbt/models/staging/stg_product_spoilage_reference.yml
- dbt/tests/product_reference_range_checks.sql

---

## 7. Review Outcome

**Review status: Completed.**

The review presentation and technical progress were presented as the mid-project review deliverable.

The following review details have not yet been supplied for this written record:
- Reviewer names or panel details.
- Specific feedback or improvement requests.
- Decisions or approvals.
- Agreed deadlines arising from the review.

These items must be added from actual meeting notes or reviewer communication. They are not inferred.

---

## 8. Key Risks and Dependencies

| Risk | Impact | Follow-up |
|---|---|---|
| Incomplete container metadata matching | Product and shipment context cannot be reliably attached to every telemetry record | Resolve metadata mapping |
| Empty RAW_ROUTE_INFO reported | Route analytics cannot rely on populated route records | Agree schema and populate validated records |
| Illustrative routes | May misrepresent operational travel | Label route evidence by source |
| Simulated GPS | Must not be presented as real tracking | Preserve source_type |
| Global benchmark prices | Not actual destination-market offers | Obtain verified local market offers |
| Product-reference uncertainty | May lead to unsupported thresholds | Verify values and canonical file |
| Duplicate event_id handling | May create duplicate business events | Agree deduplication policy |
| Superset evidence unavailable | Dashboard completion cannot be confirmed | Obtain screenshots and connection/test evidence |
| Licensing not fully confirmed | Redistribution may be restricted | Complete source-specific license checks |
| Single-event ingestion test | Does not establish sustained reliability | Run repeatable end-to-end tests |

---

## 9. Next Steps

1. Record actual reviewer feedback and decisions.
2. Convert confirmed feedback into GitHub Issues with owners and due dates.
3. Resolve container metadata matching and route schema decisions.
4. Review the latest main-branch telemetry staging model and reconcile it with the approved telemetry schema.
5. Agree duplicate event_id handling with Aditya and Manash.
6. Complete Snowflake access and repeatable ingestion tests using approved credentials.
7. Validate route, travel-time and transport-cost sources.
8. Confirm Superset connection, dashboard screenshots, filters and alert evidence with Ankush.
9. Complete the alternative-market prototype only after its required market and transport inputs are available.
10. Prepare final end-to-end validation and handover evidence.

---

## 10. Overall Assessment

The mid-project review has been completed. The project has demonstrated initial simulator/Kafka-to-Snowflake integration and successful dbt tests for telemetry and product-reference staging.

The project remains in development. Continuous ingestion, route/container integration, verified local market pricing, functional dashboard evidence and operational alert validation remain important dependencies.

**Overall status: Mid-project review completed — implementation, integration and final validation continue.**
