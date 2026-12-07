from pathlib import Path
from collections import Counter
from datetime import datetime
import json
import re
import math
import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]

LOG = (
    ROOT
    / "docs/evidence/2026-12-07_live_anomaly_simulation.txt"
)

MODEL = (
    ROOT
    / "dbt/target/compiled/atmosync/models/marts"
    / "mart_spoilage_risk.sql"
)

PRODUCTS = (
    ROOT / "data/reference/product_spoilage_reference.csv"
)

METADATA = (
    ROOT / "data/reference/container_metadata.csv"
)

# Read the PowerShell evidence file.
raw = LOG.read_bytes()

if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
    content = raw.decode("utf-16")
else:
    content = raw.decode("utf-8-sig")

required_fields = {
    "event_id",
    "container_id",
    "timestamp",
    "temperature_c",
    "humidity_pct",
    "latitude",
    "longitude",
    "source_type",
}

events = []

# Extract telemetry JSON objects from the log.
for match in re.finditer(
    r"(?ms)^\s*\{\s*\n.*?^\s*\}",
    content,
):
    try:
        event = json.loads(match.group())
    except json.JSONDecodeError:
        continue

    if (
        isinstance(event, dict)
        and required_fields.issubset(event)
    ):
        events.append(event)

print("Extracted telemetry events:", len(events))

unique_ids = {event["event_id"] for event in events}

print("Unique event IDs:", len(unique_ids))

counts = Counter(
    event["container_id"] for event in events
)

print("\nContainer event counts:")

for container, count in sorted(counts.items()):
    print(container, count)

assert len(events) == 400
assert len(unique_ids) == 400

assert counts == {
    "CONT001": 80,
    "CONT002": 80,
    "CONT003": 80,
    "CONT004": 80,
    "CONT005": 80,
}

# Local database only.
con = duckdb.connect(":memory:")

# Load reference datasets using Pandas.
metadata_df = pd.read_csv(METADATA)
products_df = pd.read_csv(PRODUCTS)

assert len(metadata_df) == 5
assert len(products_df) == 20

assert metadata_df["container_id"].is_unique
assert products_df["product_name"].is_unique

print("\nReference datasets loaded successfully.")
print("Container metadata rows:", len(metadata_df))
print("Product reference rows:", len(products_df))

# Register Pandas DataFrames in DuckDB.
con.register("metadata_df", metadata_df)
con.register("products_df", products_df)

con.execute("""
    CREATE TABLE stg_container_metadata AS
    SELECT
        upper(trim(container_id)) AS container_id,
        lower(trim(product_name)) AS product_name,
        source_type,
        current_timestamp AS ingested_at
    FROM metadata_df
""")

con.execute("""
    CREATE TABLE stg_product_spoilage_reference AS
    SELECT
        lower(trim(product_name)) AS product_name,
        recommended_temp_min_c,
        recommended_temp_max_c,
        humidity_min_pct,
        shelf_life_min_hours
    FROM products_df
""")

print("Local reference tables created successfully.")

con.execute("""
    CREATE TABLE stg_container_telemetry (
        container_id VARCHAR,
        event_ts TIMESTAMPTZ,
        event_id VARCHAR,
        temperature_c DOUBLE,
        humidity_pct DOUBLE,
        latitude DOUBLE,
        longitude DOUBLE
    )
""")

rows = []

for event in events:
    rows.append((
        event["container_id"],
        datetime.fromisoformat(
            event["timestamp"].replace("Z", "+00:00")
        ),
        event["event_id"],
        event["temperature_c"],
        event["humidity_pct"],
        event["latitude"],
        event["longitude"],
    ))

con.executemany("""
    INSERT INTO stg_container_telemetry
    VALUES (?, ?, ?, ?, ?, ?, ?)
""", rows)

# Load the actual compiled dbt model.
sql = MODEL.read_text(encoding="utf-8")

for table in (
    "stg_container_metadata",
    "stg_product_spoilage_reference",
    "stg_container_telemetry",
):
    original = f'"postgres"."staging"."{table}"'

    assert original in sql

    sql = sql.replace(original, table)


def execute_model():
    cursor = con.execute(sql)

    columns = [
        column[0] for column in cursor.description
    ]

    return {
        row[0]: dict(zip(columns, row))
        for row in cursor.fetchall()
    }


actual = execute_model()

print("\nACTUAL SIMULATION SPOILAGE RESULTS")
print("=" * 75)

for container, result in sorted(actual.items()):
    print(
        f"{container} | "
        f"Product: {result['product_name']} | "
        f"Readings: {result['reading_count']} | "
        f"Aged: {result['cumulative_aged_hours']:.10f} h | "
        f"Remaining: {result['remaining_shelf_life_pct']:.8f}% | "
        f"Risk: {result['risk_level']} | "
        f"Quality: {result['data_quality_status']}"
    )

# Count actual abnormal apple readings.
fault_count = con.execute("""
    SELECT count(*)
    FROM stg_container_telemetry
    WHERE container_id = 'CONT001'
      AND temperature_c > 4
""").fetchone()[0]

print("\nApple readings above 4C:", fault_count)

# Create a controlled baseline using the same timestamps.
# Only excessive apple temperatures are capped.
con.execute("""
    UPDATE stg_container_telemetry
    SET temperature_c = least(temperature_c, 4.0)
    WHERE container_id = 'CONT001'
""")

baseline = execute_model()

actual_apple = actual["CONT001"]
baseline_apple = baseline["CONT001"]

actual_aging = actual_apple["cumulative_aged_hours"]
baseline_aging = baseline_apple["cumulative_aged_hours"]

print("\nAPPLE FAULT VS NORMAL BASELINE")
print("=" * 75)

print("Actual aged hours:", actual_aging)
print("Baseline aged hours:", baseline_aging)

print(
    "Additional aging hours:",
    actual_aging - baseline_aging,
)

print(
    "Additional aging seconds:",
    (actual_aging - baseline_aging) * 3600,
)

if baseline_aging > 0:
    print(
        "Aging increase percentage:",
        ((actual_aging / baseline_aging) - 1) * 100,
    )

print(
    "Actual remaining shelf life:",
    actual_apple["remaining_shelf_life_hours"],
)

print(
    "Baseline remaining shelf life:",
    baseline_apple["remaining_shelf_life_hours"],
)

checks = {
    "400 telemetry events extracted":
        len(events) == 400,

    "400 unique event IDs":
        len(unique_ids) == 400,

    "Five containers returned":
        len(actual) == 5,

    "80 readings per container":
        all(
            r["reading_count"] == 80
            for r in actual.values()
        ),

    "Temperature fault present":
        fault_count > 0,

    "Temperature fault increases aging":
        actual_aging > baseline_aging,

    "Temperature fault reduces remaining shelf life":
        actual_apple["remaining_shelf_life_hours"]
        < baseline_apple["remaining_shelf_life_hours"],

    "All shelf life percentages within bounds":
        all(
            0 <= r["remaining_shelf_life_pct"] <= 100
            for r in actual.values()
        ),

    "Other containers remain unchanged":
        all(
            math.isclose(
                actual[c]["cumulative_aged_hours"],
                baseline[c]["cumulative_aged_hours"],
                rel_tol=1e-9,
                abs_tol=1e-12,
            )
            for c in actual
            if c != "CONT001"
        ),

    "Assumption-based flag retained":
        all(
            r["is_assumption_based"]
            for r in actual.values()
        ),
}

print("\nVALIDATION CHECKS")
print("=" * 75)

for name, passed in checks.items():
    print(f"{'PASS' if passed else 'FAIL'}: {name}")

passed = sum(checks.values())
failed = len(checks) - passed

print("\nTOTAL CHECKS:", len(checks))
print("PASSED:", passed)
print("FAILED:", failed)

con.close()

raise SystemExit(1 if failed else 0)