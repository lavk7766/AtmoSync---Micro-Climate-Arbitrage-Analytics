
from simulator.alert_event_manager import AlertEventManager


BASE_TIME = "2026-12-07T10:00:00Z"


def make_source_event(
    event_id="EVENT-001",
    timestamp=BASE_TIME,
    container_id="CONT001",
):
    return {
        "event_id": event_id,
        "container_id": container_id,
        "timestamp": timestamp,
        "temperature_c": 8.0,
        "humidity_pct": 92.0,
    }


def make_temperature_transition(
    status="NEW",
    timestamp=BASE_TIME,
    severity="WARNING",
    temperature=8.0,
):
    return {
        "container_id": "CONT001",
        "parameter": "temperature_c",
        "condition": "ABOVE_MAXIMUM",
        "severity": severity,
        "status": status,
        "first_seen_at": BASE_TIME,
        "last_seen_at": timestamp,
        "latest_value": temperature,
        "recommended_min": -1.0,
        "recommended_max": 4.0,
        "notification_required": status != "ONGOING",
    }


def test_new_alert_creates_persistent_event_contract():
    manager = AlertEventManager(simulator_run_id="RUN-001")

    events = manager.process(
        lifecycle_transitions=[
            make_temperature_transition()
        ],
        source_event=make_source_event(),
    )

    assert len(events) == 1

    event = events[0]

    assert event["status"] == "NEW"
    assert event["severity"] == "WARNING"
    assert event["container_id"] == "CONT001"
    assert event["parameter"] == "temperature_c"
    assert event["alert_type"] == "TEMP_HIGH"
    assert event["source_event_id"] == "EVENT-001"
    assert event["simulator_run_id"] == "RUN-001"

    assert event["alert_event_id"]
    assert event["episode_id"]

    assert event["event_payload"]["alert_event_id"] == (
        event["alert_event_id"]
    )


def test_episode_id_is_shared_across_alert_transitions():
    manager = AlertEventManager(simulator_run_id="RUN-001")

    new_events = manager.process(
        lifecycle_transitions=[
            make_temperature_transition()
        ]
    )

    sustained_events = manager.process(
        temperature_events=[
            {
                "anomaly_type": "TEMP_HIGH_SUSTAINED",
                "condition": "ABOVE_MAXIMUM",
                "status": "SUSTAINED",
                "severity": "WARNING",
                "container_id": "CONT001",
                "first_seen_at": BASE_TIME,
                "last_seen_at": "2026-12-07T10:01:00Z",
                "latest_temperature_c": 8.0,
                "recommended_min": -1.0,
                "recommended_max": 4.0,
                "notification_required": True,
            }
        ]
    )

    assert len(new_events) == 1
    assert len(sustained_events) == 1

    assert (
        new_events[0]["episode_id"]
        == sustained_events[0]["episode_id"]
    )

    assert (
        new_events[0]["alert_event_id"]
        != sustained_events[0]["alert_event_id"]
    )


def test_critical_escalation_preserves_episode_id():
    manager = AlertEventManager(simulator_run_id="RUN-001")

    new_events = manager.process(
        lifecycle_transitions=[
            make_temperature_transition()
        ]
    )

    critical_events = manager.process(
        temperature_events=[
            {
                "anomaly_type": "TEMP_HIGH_SUSTAINED",
                "condition": "ABOVE_MAXIMUM",
                "status": "ESCALATED",
                "severity": "CRITICAL",
                "container_id": "CONT001",
                "first_seen_at": BASE_TIME,
                "last_seen_at": "2026-12-07T10:05:00Z",
                "latest_temperature_c": 8.0,
                "notification_required": True,
            }
        ]
    )

    assert len(critical_events) == 1
    assert critical_events[0]["status"] == "ESCALATED"
    assert critical_events[0]["severity"] == "CRITICAL"

    assert (
        critical_events[0]["episode_id"]
        == new_events[0]["episode_id"]
    )


def test_repeated_ongoing_readings_are_not_persisted():
    manager = AlertEventManager(simulator_run_id="RUN-001")

    manager.process(
        lifecycle_transitions=[
            make_temperature_transition()
        ]
    )

    events = manager.process(
        lifecycle_transitions=[
            make_temperature_transition(
                status="ONGOING",
                timestamp="2026-12-07T10:00:05Z",
                temperature=9.0,
            )
        ]
    )

    assert events == []
    assert len(manager.history) == 1


def test_recovery_closes_active_episode():
    manager = AlertEventManager(simulator_run_id="RUN-001")

    new_events = manager.process(
        lifecycle_transitions=[
            make_temperature_transition()
        ]
    )

    recovery = make_temperature_transition(
        status="RECOVERED",
        timestamp="2026-12-07T10:01:00Z",
        temperature=2.0,
    )

    recovery["recovered_at"] = "2026-12-07T10:01:00Z"
    recovery["recovery_value"] = 2.0

    recovered_events = manager.process(
        lifecycle_transitions=[recovery]
    )

    assert len(recovered_events) == 1
    assert recovered_events[0]["status"] == "RECOVERED"
    assert recovered_events[0]["notification_required"] is True

    assert (
        recovered_events[0]["episode_id"]
        == new_events[0]["episode_id"]
    )

    assert manager.active_episodes == {}


def test_duplicate_recovery_from_monitor_is_suppressed():
    manager = AlertEventManager(simulator_run_id="RUN-001")

    manager.process(
        lifecycle_transitions=[
            make_temperature_transition()
        ]
    )

    lifecycle_recovery = make_temperature_transition(
        status="RECOVERED",
        timestamp="2026-12-07T10:01:00Z",
        temperature=2.0,
    )

    lifecycle_recovery["recovered_at"] = (
        "2026-12-07T10:01:00Z"
    )

    monitor_recovery = {
        "anomaly_type": "TEMP_HIGH_SUSTAINED",
        "condition": "ABOVE_MAXIMUM",
        "status": "RECOVERED",
        "container_id": "CONT001",
        "recovered_at": "2026-12-07T10:01:00Z",
        "latest_temperature_c": 2.0,
    }

    events = manager.process(
        lifecycle_transitions=[lifecycle_recovery],
        temperature_events=[monitor_recovery],
    )

    assert len(events) == 1
    assert events[0]["status"] == "RECOVERED"


def test_stale_sensor_warning_creates_episode():
    manager = AlertEventManager(simulator_run_id="RUN-001")

    events = manager.process(
        freshness_events=[
            {
                "anomaly_type": "SENSOR_STALE",
                "condition": "NO_VALID_TELEMETRY",
                "status": "NEW",
                "severity": "WARNING",
                "container_id": "CONT001",
                "last_valid_event_at": BASE_TIME,
                "stale_since": "2026-12-07T10:00:15Z",
                "detected_at": "2026-12-07T10:00:15Z",
                "age_seconds": 15.0,
                "notification_required": True,
            }
        ]
    )

    assert len(events) == 1
    assert events[0]["parameter"] == "sensor_freshness"
    assert events[0]["alert_type"] == "SENSOR_STALE"
    assert events[0]["severity"] == "WARNING"


def test_stale_sensor_critical_escalation_keeps_episode():
    manager = AlertEventManager(simulator_run_id="RUN-001")

    warning_events = manager.process(
        freshness_events=[
            {
                "anomaly_type": "SENSOR_STALE",
                "condition": "NO_VALID_TELEMETRY",
                "status": "NEW",
                "severity": "WARNING",
                "container_id": "CONT001",
                "last_valid_event_at": BASE_TIME,
                "stale_since": "2026-12-07T10:00:15Z",
                "detected_at": "2026-12-07T10:00:15Z",
            }
        ]
    )

    critical_events = manager.process(
        freshness_events=[
            {
                "anomaly_type": "SENSOR_STALE",
                "condition": "NO_VALID_TELEMETRY",
                "status": "ESCALATED",
                "severity": "CRITICAL",
                "container_id": "CONT001",
                "last_valid_event_at": BASE_TIME,
                "detected_at": "2026-12-07T10:01:00Z",
                "age_seconds": 60.0,
            }
        ]
    )

    assert len(warning_events) == 1
    assert len(critical_events) == 1

    assert (
        critical_events[0]["episode_id"]
        == warning_events[0]["episode_id"]
    )

    assert critical_events[0]["severity"] == "CRITICAL"


def test_stale_sensor_recovery_closes_episode():
    manager = AlertEventManager(simulator_run_id="RUN-001")

    warning_events = manager.process(
        freshness_events=[
            {
                "anomaly_type": "SENSOR_STALE",
                "condition": "NO_VALID_TELEMETRY",
                "status": "NEW",
                "severity": "WARNING",
                "container_id": "CONT001",
                "last_valid_event_at": BASE_TIME,
                "stale_since": "2026-12-07T10:00:15Z",
                "detected_at": "2026-12-07T10:00:15Z",
            }
        ]
    )

    recovery_events = manager.process(
        freshness_events=[
            {
                "anomaly_type": "SENSOR_STALE",
                "condition": "NO_VALID_TELEMETRY",
                "status": "RECOVERED",
                "severity": "WARNING",
                "container_id": "CONT001",
                "last_valid_event_at": BASE_TIME,
                "recovered_at": "2026-12-07T10:00:25Z",
            }
        ]
    )

    assert len(recovery_events) == 1
    assert recovery_events[0]["status"] == "RECOVERED"

    assert (
        recovery_events[0]["episode_id"]
        == warning_events[0]["episode_id"]
    )

    assert manager.active_episodes == {}


def test_same_transition_has_deterministic_event_id():
    transition = make_temperature_transition()

    first_manager = AlertEventManager(
        simulator_run_id="RUN-001"
    )

    second_manager = AlertEventManager(
        simulator_run_id="RUN-001"
    )

    first = first_manager.process(
        lifecycle_transitions=[transition]
    )

    second = second_manager.process(
        lifecycle_transitions=[transition]
    )

    assert first[0]["alert_event_id"] == (
        second[0]["alert_event_id"]
    )

    assert first[0]["episode_id"] == second[0]["episode_id"]


def test_different_simulator_runs_create_different_episodes():
    transition = make_temperature_transition()

    first = AlertEventManager(
        simulator_run_id="RUN-001"
    ).process(lifecycle_transitions=[transition])

    second = AlertEventManager(
        simulator_run_id="RUN-002"
    ).process(lifecycle_transitions=[transition])

    assert first[0]["episode_id"] != second[0]["episode_id"]


def test_unsupported_severity_is_rejected():
    manager = AlertEventManager(simulator_run_id="RUN-001")

    transition = make_temperature_transition(
        severity="EXTREME"
    )

    try:
        manager.process(lifecycle_transitions=[transition])
    except ValueError as exc:
        assert "severity" in str(exc).lower()
    else:
        raise AssertionError("Expected invalid severity to be rejected")
