from ingestion.active_alert_repository import (
    ACTIVE_ALERT_EPISODES_SQL,
    RESULT_COLUMNS,
    load_active_alert_episodes,
    LAST_VALID_TELEMETRY_SQL,
    load_last_valid_telemetry_timestamps,
)


class FakeCursor:
    def __init__(self, rows=None, error=None):
        self.rows = rows or []
        self.error = error
        self.executed_query = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def execute(self, query):
        self.executed_query = query
        if self.error:
            raise self.error

    def fetchall(self):
        return self.rows


class FakeConnection:
    def __init__(self, rows=None, error=None):
        self.fake_cursor = FakeCursor(rows, error)
        self.closed = False

    def cursor(self):
        return self.fake_cursor

    def close(self):
        self.closed = True


def make_episode_row():
    return (
        "EPISODE-001",
        "CONT001",
        "temperature_c",
        "TEMP_HIGH",
        "ESCALATED",
        "CRITICAL",
        "ABOVE_MAXIMUM",
        "2026-12-07T10:00:00Z",
        "2026-12-07T10:05:00Z",
        8.0,
        -1.0,
        4.0,
    )


def test_load_active_alert_episodes_returns_database_rows():
    connection = FakeConnection(rows=[make_episode_row()])

    episodes = load_active_alert_episodes(
        connection_factory=lambda: connection
    )

    assert len(episodes) == 1
    assert episodes[0]["episode_id"] == "EPISODE-001"
    assert episodes[0]["container_id"] == "CONT001"
    assert episodes[0]["status"] == "ESCALATED"
    assert episodes[0]["severity"] == "CRITICAL"

    assert connection.closed is True


def test_query_selects_latest_unresolved_episode_per_parameter():
    connection = FakeConnection()

    load_active_alert_episodes(
        connection_factory=lambda: connection
    )

    query = connection.fake_cursor.executed_query

    assert query == ACTIVE_ALERT_EPISODES_SQL
    assert "PARTITION BY episode_id" in query
    assert "PARTITION BY container_id, parameter" not in query
    assert "'RECOVERED', 'RESOLVED', 'OBSERVED'" in query

    ranking_position = query.index("WHERE episode_event_rank = 1")
    status_filter_position = query.index(
        "AND status NOT IN"
    )

    assert ranking_position < status_filter_position

def test_load_active_alert_episodes_returns_empty_list():
    connection = FakeConnection(rows=[])

    episodes = load_active_alert_episodes(
        connection_factory=lambda: connection
    )

    assert episodes == []
    assert connection.closed is True


def test_connection_closes_when_query_fails():
    connection = FakeConnection(
        error=RuntimeError("Database query failed")
    )

    try:
        load_active_alert_episodes(
            connection_factory=lambda: connection
        )
    except RuntimeError as exc:
        assert str(exc) == "Database query failed"
    else:
        raise AssertionError("Expected database error")

    assert connection.closed is True


def test_result_columns_match_database_row_shape():
    assert len(RESULT_COLUMNS) == len(make_episode_row())
def test_load_last_valid_telemetry_timestamps_returns_container_mapping():
    connection = FakeConnection(rows=[
        ("CONT001", "2026-12-07T10:00:00Z"),
        ("CONT002", "2026-12-07T10:05:00Z"),
    ])

    result = load_last_valid_telemetry_timestamps(
        connection_factory=lambda: connection
    )

    assert result == {
        "CONT001": "2026-12-07T10:00:00Z",
        "CONT002": "2026-12-07T10:05:00Z",
    }

    assert connection.closed is True


def test_telemetry_query_selects_latest_event_per_container():
    connection = FakeConnection()

    load_last_valid_telemetry_timestamps(
        connection_factory=lambda: connection
    )

    query = connection.fake_cursor.executed_query

    assert query == LAST_VALID_TELEMETRY_SQL
    assert "DISTINCT ON" in query
    assert "raw.raw_container_telemetry" in query
    assert "event_payload ->> 'timestamp'" in query
    assert "TIMESTAMPTZ DESC" in query