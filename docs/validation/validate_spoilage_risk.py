from pathlib import Path
from datetime import datetime, timedelta
import math
import duckdb


ROOT = Path(__file__).resolve().parents[2]

MODEL = (
    ROOT
    / "dbt/target/compiled/atmosync/models/marts"
    / "mart_spoilage_risk.sql"
)

sql = MODEL.read_text(encoding="utf-8")

# Redirect compiled PostgreSQL references to local tables.
for table in (
    "stg_container_metadata",
    "stg_product_spoilage_reference",
    "stg_container_telemetry",
):
    original = f'"postgres"."staging"."{table}"'

    if original not in sql:
        raise RuntimeError(f"Expected reference missing: {original}")

    sql = sql.replace(original, table)

assert "or missing_sensor_reading_count > 0" in sql



# Local in-memory database only.
con = duckdb.connect(":memory:")

con.execute("""
    CREATE TABLE stg_container_metadata (
        container_id VARCHAR,
        product_name VARCHAR,
        source_type VARCHAR,
        ingested_at TIMESTAMP
    )
""")

con.execute("""
    CREATE TABLE stg_product_spoilage_reference (
        product_name VARCHAR,
        recommended_temp_min_c DOUBLE,
        recommended_temp_max_c DOUBLE,
        humidity_min_pct DOUBLE,
        shelf_life_min_hours DOUBLE
    )
""")

con.execute("""
    CREATE TABLE stg_container_telemetry (
        container_id VARCHAR,
        event_ts TIMESTAMP,
        event_id VARCHAR,
        temperature_c DOUBLE,
        humidity_pct DOUBLE,
        latitude DOUBLE,
        longitude DOUBLE
    )
""")

con.execute("""
    INSERT INTO stg_product_spoilage_reference
    VALUES
        ('apple', -1, 4, 90, 720),
        ('test_product', -1, 4, 90, 1)
""")

start = datetime(2026, 12, 7, 10, 0, 0)


def add_scenario(container, readings, product="apple"):
    con.execute(
        """
        INSERT INTO stg_container_metadata
        VALUES (?, ?, ?, ?)
        """,
        [container, product, "synthetic_simulated", start],
    )

    rows = []

    for index, (seconds, temp, humidity) in enumerate(readings):
        rows.append((
            container,
            start + timedelta(seconds=seconds),
            f"{container}_{index}",
            temp,
            humidity,
            28.6139,
            77.2090,
        ))

    con.executemany(
        """
        INSERT INTO stg_container_telemetry
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        rows,
    )


# Scenario 1: Normal temperature.
add_scenario("NORMAL_TEMP", [
    (0, 4, 93),
    (5, 4, 93),
    (10, 4, 93),
])

# Scenario 2: Actual simulated temperature fault.
add_scenario("HIGH_TEMP_9", [
    (0, 9, 75),
    (5, 9, 75),
    (10, 9, 75),
])

# Scenario 3: Double aging rate.
add_scenario("HIGH_TEMP_14", [
    (0, 14, 93),
    (5, 14, 93),
    (10, 14, 93),
])

# Scenario 4: Four times normal aging rate.
add_scenario("HIGH_TEMP_24", [
    (0, 24, 93),
    (5, 24, 93),
    (10, 24, 93),
])

# Scenario 5: Missing temperature.
add_scenario("MISSING_TEMP", [
    (0, 4, 93),
    (5, None, 93),
    (10, 4, 93),
])

# Scenario 6: Missing humidity.
add_scenario("MISSING_HUM", [
    (0, 4, 93),
    (5, 4, None),
    (10, 4, 93),
])

# Scenario 7: Long telemetry gap.
add_scenario("LONG_GAP", [
    (0, 4, 93),
    (5, 4, 93),
    (35, 4, 93),
])

# Scenario 8: Single reading.
add_scenario("SINGLE_READING", [
    (0, 4, 93),
])

# Scenario 9: Recovery after temperature fault.
add_scenario("RECOVERY", [
    (0, 9, 75),
    (5, 9, 75),
    (10, 3.01, 94.44),
    (15, 3.01, 94.44),
])

# Scenario 10: Exactly 50% shelf life remaining.
add_scenario(
    "WARNING_BOUNDARY",
    [(s, 4, 93) for s in range(0, 1801, 5)],
    "test_product",
)

# Scenario 11: Exactly 25% shelf life remaining.
add_scenario(
    "HIGH_RISK_BOUNDARY",
    [(s, 4, 93) for s in range(0, 2701, 5)],
    "test_product",
)

# Execute the actual compiled model.
cursor = con.execute(sql)

columns = [column[0] for column in cursor.description]

results = {
    row[0]: dict(zip(columns, row))
    for row in cursor.fetchall()
}

passed = 0
failed = 0


def check(name, condition):
    global passed, failed

    if condition:
        print(f"PASS: {name}")
        passed += 1
    else:
        print(f"FAIL: {name}")
        failed += 1


def close(actual, expected):
    return math.isclose(
        actual,
        expected,
        rel_tol=1e-8,
        abs_tol=1e-9,
    )


normal = results["NORMAL_TEMP"]["cumulative_aged_hours"]

check(
    "Normal aging calculation",
    close(normal, 10 / 3600),
)

check(
    "9C aging factor",
    close(
        results["HIGH_TEMP_9"]["cumulative_aged_hours"],
        normal * math.sqrt(2),
    ),
)

check(
    "14C aging factor",
    close(
        results["HIGH_TEMP_14"]["cumulative_aged_hours"],
        normal * 2,
    ),
)

check(
    "24C aging factor",
    close(
        results["HIGH_TEMP_24"]["cumulative_aged_hours"],
        normal * 4,
    ),
)

check(
    "Missing temperature produces unknown exposure",
    close(
        results["MISSING_TEMP"]["unknown_exposure_hours"],
        10 / 3600,
    ),
)

check(
    "Missing temperature does not create aging",
    close(
        results["MISSING_TEMP"]["cumulative_aged_hours"],
        0,
    ),
)

check(
    "Missing temperature quality classification",
    results["MISSING_TEMP"]["data_quality_status"]
    == "INCOMPLETE_COVERAGE",
)

check(
    "Missing humidity quality classification",
    results["MISSING_HUM"]["data_quality_status"]
    == "INCOMPLETE_COVERAGE",
)

check(
    "Long gap unknown exposure",
    close(
        results["LONG_GAP"]["unknown_exposure_hours"],
        30 / 3600,
    ),
)

check(
    "Long gap quality classification",
    results["LONG_GAP"]["data_quality_status"]
    == "INCOMPLETE_COVERAGE",
)

check(
    "Single reading classification",
    results["SINGLE_READING"]["data_quality_status"]
    == "INSUFFICIENT_READINGS",
)

check(
    "Recovery aging calculation",
    close(
        results["RECOVERY"]["cumulative_aged_hours"],
        (10 * math.sqrt(2) + 5) / 3600,
    ),
)

check(
    "High temperature reduces remaining shelf life",
    results["HIGH_TEMP_9"]["remaining_shelf_life_hours"]
    < results["NORMAL_TEMP"]["remaining_shelf_life_hours"],
)

check(
    "WARNING boundary at 50 percent",
    results["WARNING_BOUNDARY"]["risk_level"] == "WARNING",
)

check(
    "HIGH_RISK boundary at 25 percent",
    results["HIGH_RISK_BOUNDARY"]["risk_level"] == "HIGH_RISK",
)

check(
    "Normal temperature data quality",
    results["NORMAL_TEMP"]["data_quality_status"] == "OBSERVED",
)

print("\n" + "=" * 75)
print("SPOILAGE VALIDATION RESULTS")
print("=" * 75)

for container, result in sorted(results.items()):
    print(
        f"{container:22} | "
        f"Aged: {result['cumulative_aged_hours']:.8f} h | "
        f"Remaining: {result['remaining_shelf_life_hours']:.8f} h | "
        f"Risk: {result['risk_level']} | "
        f"Quality: {result['data_quality_status']}"
    )

print("\n" + "=" * 75)
print(f"TOTAL CHECKS: {passed + failed}")
print(f"PASSED: {passed}")
print(f"FAILED: {failed}")
print("=" * 75)

print("\nFLOATING-POINT PRECISION INVESTIGATION")

for container in (
    "WARNING_BOUNDARY",
    "HIGH_RISK_BOUNDARY",
):
    result = results[container]

    print(f"\nContainer: {container}")

    print(
        "Cumulative aged hours:",
        format(result["cumulative_aged_hours"], ".17f"),
    )

    print(
        "Remaining shelf life hours:",
        format(result["remaining_shelf_life_hours"], ".17f"),
    )

    print(
        "Remaining shelf life percentage:",
        format(result["remaining_shelf_life_pct"], ".17f"),
    )

    print("Risk level:", result["risk_level"])

con.close()

raise SystemExit(1 if failed else 0)