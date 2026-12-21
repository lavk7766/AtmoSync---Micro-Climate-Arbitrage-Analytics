-- AtmoSync: Proposed missing sensor validation
-- Date: 2026-12-03
-- Author: Manash Mandal
-- Read-only validation using isolated test database.

WITH readings AS (
    SELECT
        EVENT_PAYLOAD:container_id::VARCHAR AS container_id,
        EVENT_PAYLOAD:event_id::VARCHAR AS event_id,
        EVENT_PAYLOAD:timestamp::TIMESTAMP_TZ AS event_ts,
        EVENT_PAYLOAD:temperature_c::FLOAT AS temperature_c,
        EVENT_PAYLOAD:humidity_pct::FLOAT AS humidity_pct
    FROM ATMOSYNC_TEST_MANASH.RAW.RAW_CONTAINER_TELEMETRY
),

ordered_readings AS (
    SELECT
        *,
        LEAD(event_ts) OVER (
            PARTITION BY container_id
            ORDER BY event_ts, event_id
        ) AS next_event_ts,
        LEAD(temperature_c) OVER (
            PARTITION BY container_id
            ORDER BY event_ts, event_id
        ) AS next_temperature_c
    FROM readings
),

intervals AS (
    SELECT
        *,
        DATEDIFF(
            'second', event_ts, next_event_ts
        ) AS interval_seconds
    FROM ordered_readings
),

classified AS (
    SELECT
        *,
        CASE
            WHEN interval_seconds BETWEEN 1 AND 15
                AND temperature_c IS NOT NULL
                AND next_temperature_c IS NOT NULL
            THEN interval_seconds
            ELSE 0
        END AS observed_seconds,

        CASE
            WHEN interval_seconds > 0
                AND (
                    interval_seconds > 15
                    OR temperature_c IS NULL
                    OR next_temperature_c IS NULL
                )
            THEN interval_seconds
            ELSE 0
        END AS unknown_seconds
    FROM intervals
)

SELECT
    container_id,
    COUNT(*) AS reading_count,
    COUNT_IF(temperature_c IS NULL)
        AS missing_temperature_count,
    COUNT_IF(humidity_pct IS NULL)
        AS missing_humidity_count,
    SUM(observed_seconds) AS observed_seconds,
    SUM(unknown_seconds) AS unknown_seconds,

    CASE
        WHEN COUNT(*) < 2
            THEN 'INSUFFICIENT_READINGS'
        WHEN SUM(unknown_seconds) > 0
            OR COUNT_IF(temperature_c IS NULL) > 0
            OR COUNT_IF(humidity_pct IS NULL) > 0
            THEN 'INCOMPLETE_COVERAGE'
        ELSE 'OBSERVED'
    END AS data_quality_status

FROM classified
GROUP BY container_id
ORDER BY container_id;
