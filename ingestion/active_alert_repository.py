"""Read the latest active alert episodes from PostgreSQL."""

from collections.abc import Mapping

from ingestion.kafka_alerts_to_postgresql import connect_postgresql


RESULT_COLUMNS = (
    "episode_id",
    "container_id",
    "parameter",
    "alert_type",
    "status",
    "severity",
    "condition",
    "first_seen_at",
    "last_seen_at",
    "observed_value",
    "recommended_min",
    "recommended_max",
)


ACTIVE_ALERT_EPISODES_SQL = """
WITH ranked_episode_events AS (
    SELECT
        episode_id,
        container_id,
        parameter,
        alert_type,
        status,
        severity,
        condition,
        first_seen_at,
        last_seen_at,
        observed_value,
        recommended_min,
        recommended_max,
        event_ts,
        ingested_at,
        alert_event_id,
        ROW_NUMBER() OVER (
            PARTITION BY episode_id
            ORDER BY
                event_ts DESC,
                ingested_at DESC,
                kafka_topic DESC,
                kafka_partition DESC,
                kafka_offset DESC,
                alert_event_id DESC
        ) AS episode_event_rank
    FROM raw.raw_container_alert_events
)
SELECT
    episode_id,
    container_id,
    parameter,
    alert_type,
    status,
    severity,
    condition,
    first_seen_at,
    last_seen_at,
    observed_value,
    recommended_min,
    recommended_max
FROM ranked_episode_events
WHERE episode_event_rank = 1
  AND status NOT IN ('RECOVERED', 'RESOLVED', 'OBSERVED')
ORDER BY container_id, parameter, alert_type;
"""
LAST_VALID_TELEMETRY_SQL = """
SELECT DISTINCT ON (
    UPPER(BTRIM(event_payload ->> 'container_id'))
)
    UPPER(BTRIM(event_payload ->> 'container_id')) AS container_id,
    event_payload ->> 'timestamp' AS last_seen_at
FROM raw.raw_container_telemetry
WHERE jsonb_typeof(event_payload) = 'object'
  AND NULLIF(BTRIM(event_payload ->> 'container_id'), '') IS NOT NULL
  AND NULLIF(BTRIM(event_payload ->> 'timestamp'), '') IS NOT NULL
ORDER BY
    UPPER(BTRIM(event_payload ->> 'container_id')),
    (event_payload ->> 'timestamp')::TIMESTAMPTZ DESC,
    ingested_at DESC,
    kafka_topic DESC,
    kafka_partition DESC,
    kafka_offset DESC;
"""


def load_active_alert_episodes(connection_factory=None):
    """Return the latest unresolved episode for each container parameter."""
    factory = connection_factory or connect_postgresql
    connection = factory()

    try:
        with connection.cursor() as cursor:
            cursor.execute(ACTIVE_ALERT_EPISODES_SQL)
            rows = cursor.fetchall()

        episodes = []

        for row in rows:
            if isinstance(row, Mapping):
                episode = {
                    column: row[column]
                    for column in RESULT_COLUMNS
                }
            else:
                if len(row) != len(RESULT_COLUMNS):
                    raise ValueError(
                        "Unexpected active episode row shape"
                    )

                episode = dict(zip(RESULT_COLUMNS, row))

            episodes.append(episode)

        return episodes

    finally:
        connection.close()
def load_last_valid_telemetry_timestamps(connection_factory=None):
    """Return the latest persisted telemetry timestamp per container."""
    factory = connection_factory or connect_postgresql
    connection = factory()

    try:
        with connection.cursor() as cursor:
            cursor.execute(LAST_VALID_TELEMETRY_SQL)
            rows = cursor.fetchall()

        last_seen = {}

        for row in rows:
            if isinstance(row, Mapping):
                container_id = row["container_id"]
                timestamp = row["last_seen_at"]
            else:
                if len(row) != 2:
                    raise ValueError(
                        "Unexpected telemetry timestamp row shape"
                    )

                container_id, timestamp = row

            if not isinstance(container_id, str) or not container_id.strip():
                raise ValueError("Invalid telemetry container_id")

            if timestamp is None:
                raise ValueError("Telemetry timestamp cannot be null")

            last_seen[container_id.strip().upper()] = timestamp

        return last_seen

    finally:
        connection.close()