import duckdb

con = duckdb.connect(":memory:")

con.execute("""
CREATE TABLE sensor_cases (
    scenario VARCHAR,
    temperature_c DOUBLE,
    recommended_min DOUBLE,
    recommended_max DOUBLE,
    gap_seconds DOUBLE,
    previous_alert_active BOOLEAN
)
""")

records = [
    ("MISSING_TEMPERATURE", None, 0, 4, 5, True),
    ("LONG_TELEMETRY_GAP", 8, 0, 4, 20, True),
    ("HYSTERESIS_BOUNDARY", 3.8, 0, 4, 5, True),
    ("VALID_RECOVERY", 3.4, 0, 4, 5, True),
    ("ONGOING_BREACH", 8, 0, 4, 5, True),
    ("NORMAL_READING", 2, 0, 4, 5, False)
]

con.executemany(
    "INSERT INTO sensor_cases VALUES (?, ?, ?, ?, ?, ?)",
    records
)

con.execute("""
CREATE VIEW sensor_validation AS
SELECT *,
    CASE
        WHEN temperature_c IS NULL
            THEN 'UNKNOWN_SENSOR'
        WHEN gap_seconds > 10
            THEN 'INTERRUPTED'
        WHEN previous_alert_active
            AND temperature_c BETWEEN
                recommended_min AND recommended_max - 0.5
            THEN 'RECOVERED'
        WHEN previous_alert_active
            THEN 'ACTIVE'
        WHEN temperature_c BETWEEN
            recommended_min AND recommended_max
            THEN 'NORMAL'
        ELSE 'NEW'
    END AS proposed_status
FROM sensor_cases
""")

con.sql("""
SELECT scenario, temperature_c, gap_seconds,
       proposed_status
FROM sensor_validation
ORDER BY scenario
""").show()

expected = {
    "MISSING_TEMPERATURE": "UNKNOWN_SENSOR",
    "LONG_TELEMETRY_GAP": "INTERRUPTED",
    "HYSTERESIS_BOUNDARY": "ACTIVE",
    "VALID_RECOVERY": "RECOVERED",
    "ONGOING_BREACH": "ACTIVE",
    "NORMAL_READING": "NORMAL"
}

passed = 0

for scenario, expected_status in expected.items():
    actual = con.execute(
        """SELECT proposed_status
           FROM sensor_validation
           WHERE scenario = ?""",
        [scenario]
    ).fetchone()[0]

    success = actual == expected_status
    passed += int(success)

    print(
        f"{'PASS' if success else 'FAIL'}: "
        f"{scenario} | Expected={expected_status} "
        f"| Actual={actual}"
    )

print(f"\nTOTAL: {len(expected)}")
print(f"PASSED: {passed}")
print(f"FAILED: {len(expected) - passed}")

con.close()

if passed != len(expected):
    raise SystemExit(1)
