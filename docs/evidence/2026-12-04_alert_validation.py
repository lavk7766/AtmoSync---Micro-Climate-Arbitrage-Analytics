import duckdb

con = duckdb.connect(":memory:")

con.execute("""
CREATE TABLE alert_events (
    alert_event_id VARCHAR,
    episode_id VARCHAR,
    container_id VARCHAR,
    parameter VARCHAR,
    event_ts TIMESTAMP,
    status VARCHAR,
    observed_value DOUBLE,
    notification_required BOOLEAN
)
""")

records = [
    ("E001", "A001", "CONT001", "temperature_c",
     "2026-12-04 10:00:00", "NEW", 8.0, True),

    ("E002", "A001", "CONT001", "temperature_c",
     "2026-12-04 10:00:05", "ONGOING", 9.0, False),

    ("E003", "A001", "CONT001", "temperature_c",
     "2026-12-04 10:00:10", "RECOVERED", 3.0, True),

    ("E004", "A002", "CONT002", "temperature_c",
     "2026-12-04 10:00:00", "NEW", 12.0, True),

    ("E005", "A002", "CONT002", "temperature_c",
     "2026-12-04 10:00:05", "ONGOING", 13.0, False),

    ("E005", "A002", "CONT002", "temperature_c",
     "2026-12-04 10:00:05", "ONGOING", 13.0, False),

    ("E006", "A003", "CONT003", "humidity_pct",
     "2026-12-04 10:00:00", "NEW", 98.0, True),

    ("E007", "A003", "CONT003", "humidity_pct",
     "2026-12-04 10:00:05", "RECOVERED", 90.0, True)
]

con.executemany(
    "INSERT INTO alert_events VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
    records
)

print("DuckDB version:", duckdb.__version__)

print("\n--- RAW ALERT RECORDS ---")
con.sql("""
    SELECT *
    FROM alert_events
    ORDER BY container_id, event_ts
""").show()

print("\n--- RECORD COUNTS ---")
con.sql("""
    SELECT
        COUNT(*) AS total_records,
        COUNT(DISTINCT alert_event_id) AS unique_events,
        COUNT(DISTINCT container_id) AS total_containers,
        COUNT(*) - COUNT(DISTINCT alert_event_id)
            AS duplicate_records
    FROM alert_events
""").show()


print("\n--- DEDUPLICATED ALERT EVENTS ---")

con.execute("""
CREATE VIEW clean_alert_events AS
SELECT DISTINCT *
FROM alert_events
""")

con.sql("""
SELECT *
FROM clean_alert_events
ORDER BY container_id, event_ts
""").show()

print("\n--- ALERT EPISODE HISTORY ---")

con.execute("""
CREATE VIEW alert_history AS
WITH ranked AS (
    SELECT *,
        ROW_NUMBER() OVER (
            PARTITION BY container_id, parameter, episode_id
            ORDER BY event_ts DESC, alert_event_id DESC
        ) AS rn
    FROM clean_alert_events
),
summary AS (
    SELECT
        episode_id,
        container_id,
        parameter,
        MIN(event_ts) AS started_at,
        MAX(event_ts) AS last_event_at,
        COUNT(*) AS event_count,
        COUNT(*) FILTER (
            WHERE notification_required
        ) AS notification_count
    FROM clean_alert_events
    GROUP BY episode_id, container_id, parameter
)
SELECT
    s.*,
    r.status AS latest_status,
    CASE
        WHEN r.status = 'RECOVERED' THEN 'RECOVERED'
        WHEN r.status IN ('NEW', 'ONGOING') THEN 'ACTIVE'
        ELSE 'UNKNOWN'
    END AS episode_status,
    DATE_DIFF(
        'second', s.started_at, s.last_event_at
    ) AS recorded_duration_seconds,
    CASE
        WHEN r.status = 'RECOVERED'
        THEN s.last_event_at
        ELSE NULL
    END AS recovered_at
FROM summary s
JOIN ranked r
    ON s.episode_id = r.episode_id
    AND s.container_id = r.container_id
    AND s.parameter = r.parameter
    AND r.rn = 1
""")

con.sql("""
SELECT
    container_id,
    parameter,
    episode_status,
    event_count,
    notification_count,
    recorded_duration_seconds
FROM alert_history
ORDER BY container_id
""").show()

print("\n--- ACTIVE ALERTS ---")

con.sql("""
SELECT
    container_id,
    parameter,
    latest_status,
    recorded_duration_seconds
FROM alert_history
WHERE episode_status = 'ACTIVE'
""").show()

print("\n--- AUTOMATED VALIDATION CHECKS ---")

checks = [
    (
        "Duplicate removal",
        "SELECT COUNT(*) FROM clean_alert_events",
        7
    ),
    (
        "Independent alert episodes",
        "SELECT COUNT(*) FROM alert_history",
        3
    ),
    (
        "Active alert count",
        """SELECT COUNT(*) FROM alert_history
           WHERE episode_status = 'ACTIVE'""",
        1
    ),
    (
        "Recovered alert count",
        """SELECT COUNT(*) FROM alert_history
           WHERE episode_status = 'RECOVERED'""",
        2
    ),
    (
        "CONT001 recovery duration",
        """SELECT recorded_duration_seconds
           FROM alert_history
           WHERE container_id = 'CONT001'""",
        10
    ),
    (
        "CONT002 duplicate-free event count",
        """SELECT event_count FROM alert_history
           WHERE container_id = 'CONT002'""",
        2
    ),
    (
        "Total required notifications",
        "SELECT SUM(notification_count) FROM alert_history",
        5
    )
]

passed = 0

for name, query, expected in checks:
    actual = con.execute(query).fetchone()[0]
    success = actual == expected

    if success:
        passed += 1

    result = "PASS" if success else "FAIL"

    print(
        f"{result}: {name} | "
        f"Expected={expected} | Actual={actual}"
    )

print(f"\nTOTAL: {len(checks)}")
print(f"PASSED: {passed}")
print(f"FAILED: {len(checks) - passed}")

con.close()

if passed != len(checks):
    raise SystemExit(1)
