# Route and Container Integration Review

Date: 2026-12-02
Author: Manash Mandal
Role: Snowflake, dbt and SQL Developer

## 1. Objective

Review existing container and route metadata, identify
integration gaps and propose a Snowflake and dbt design
without creating duplicate tables.

## 2. Snowflake Verification

Existing tables:
- ATMOSYNC.RAW.RAW_CONTAINER_TELEMETRY
- ATMOSYNC.RAW.RAW_CONTAINER_METADATA
- ATMOSYNC.RAW.RAW_ROUTE_INFO

Observed results:
- Total telemetry records: 113
- Distinct telemetry container IDs: 9
- Container metadata records: 2
- Route records: 0
- Telemetry records with matching metadata: 4
- Telemetry records without matching metadata: 109
- Metadata coverage: 3.54 percent

CONT001 to CONT005 have 105 telemetry records
but no matching Snowflake container metadata.

## 3. Existing Container Metadata

Aditya's container_metadata.csv contains:

| Container | Product | Quantity kg | Origin | Destination |
|---|---|---:|---|---|
| CONT001 | Apple | 1000 | Delhi | Lucknow |
| CONT002 | Banana | 1000 | Mumbai | Solapur |
| CONT003 | Orange | 800 | Bengaluru | Kurnool |
| CONT004 | Tomato | 500 | Kolkata | Patna |
| CONT005 | Strawberry | 300 | Mumbai | Mangaluru |

All records are labelled synthetic_simulated.

The existing Snowflake container metadata table
supports all eight CSV fields and ingested_at.

Reuse these records after team approval.

## 4. Route Data Review

CONT001:
- Transport mode: road
- Origin: Delhi
- Via: Agra
- Destination: Lucknow
- Routing engine: OSRM
- Distance: 533.88 km
- Estimated travel time: 6.62 hours
- Coordinate count: 4874
- Retrieved date: 2026-11-07

CONT002: Mumbai-Pune-Solapur, rail, illustrative.
CONT003: Bengaluru-Chennai-Kurnool, road, illustrative.
CONT004: Kolkata-Ranchi-Patna, rail, illustrative.
CONT005: Mumbai-Goa-Mangaluru, sea, illustrative.

Sourced route geometry must not be confused with
independently observed GPS measurements.

## 5. Proposed Schema Changes

Reuse existing RAW tables.

Proposed container metadata addition:
- route_id VARCHAR

Proposed route metadata additions:
- route_id VARCHAR
- transport_mode VARCHAR
- route_source VARCHAR
- route_status VARCHAR
- routing_engine VARCHAR
- route_coordinates VARIANT
- coordinate_system VARCHAR
- coordinate_order VARCHAR
- retrieved_at TIMESTAMP_TZ

Existing distance, duration, cost and currency fields
should be retained.

Unknown transport costs must remain NULL.

## 6. Keys and Relationships

Telemetry event_id: VARCHAR, unique after deduplication.
Container container_id: VARCHAR, normalized uppercase.
Route route_id: VARCHAR, proposed unique identifier.
Batch batch_id: VARCHAR, identifies shipment batch.
Telemetry event_ts: TIMESTAMP_TZ.
Latitude and longitude: FLOAT.

Relationship:
Telemetry.container_id -> Container.container_id
Container.route_id -> Route.route_id

This simple relationship assumes one active route
per container. Historical shipments require a batch
or time-based route assignment.

## 7. Proposed dbt Integration

Reuse existing models:
- stg_container_telemetry
- stg_container_metadata

Proposed models:
- stg_route_info
- int_container_route_telemetry

Use LEFT JOIN to preserve unmatched telemetry.

Proposed SQL after schema approval:

SELECT
    t.*,
    c.product_name,
    c.batch_id,
    c.route_id,
    r.distance_km,
    r.estimated_travel_hours,
    r.transport_mode,
    r.route_status
FROM stg_container_telemetry t
LEFT JOIN stg_container_metadata c
    ON UPPER(TRIM(t.container_id)) = c.container_id
LEFT JOIN stg_route_info r
    ON c.route_id = r.route_id;

This is a design example, not executed SQL.
Metadata and route keys must be unique at the
selected grain to prevent duplicated telemetry.

## 8. GitHub Integration Issues

Reviewed main commit 337323d and manash commit 59ceb7a.

- Main stg_container_telemetry.sql contains product
  spoilage reference logic instead of telemetry logic.
- Main uses atmosync_raw while manash uses raw.
- Main references raw_product_spoilage_reference,
  while the observed Snowflake table is
  PRODUCT_SPOILAGE_REFERENCE.
- The spoilage risk mart and its three tests exist
  on manash but are absent from the reviewed main.
- Route staging is not currently available.

These findings are based on static code inspection.
Runtime impact on main has not been tested.

## 9. Proposed Validation Tests

- Unique and non-null event IDs.
- Unique container keys for active metadata.
- Unique and non-null route IDs.
- Positive container quantities.
- Valid latitude and longitude ranges.
- Positive route distance and travel duration.
- Valid transport modes and route provenance.
- Telemetry-to-metadata coverage checks.
- No row multiplication after joins.
- Separate simulated and observed GPS classifications.

## 10. Dependencies and Blockers

- Obtain Lav's schema decision log and approval.
- Confirm container-product assignments with Aditya.
- Approve loading the five synthetic metadata records.
- Confirm route IDs and route provenance classifications.
- Reconcile main branch dbt source definitions.
- Resolve incorrect telemetry staging SQL.
- Confirm historical shipment association requirements.

## 11. Status

Schema review and proposed SQL integration design
completed.

Implementation is pending team approval.

No Snowflake tables were altered, no new records
were inserted and no branches were merged during
this review.
