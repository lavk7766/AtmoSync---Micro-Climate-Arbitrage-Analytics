
from datetime import datetime, timedelta, timezone

import pytest

from simulator.sensor_freshness import SensorFreshnessMonitor


BASE_TIME = datetime(2026, 12, 7, 10, 0, 0, tzinfo=timezone.utc)


def make_event(container_id, timestamp):
    return {
        "container_id": container_id,
        "timestamp": timestamp.isoformat(),
    }


def make_monitor():
    return SensorFreshnessMonitor(
        warning_after_seconds=15.0,
        critical_after_seconds=60.0,
    )


def test_container_is_not_stale_before_warning_threshold():
    monitor = make_monitor()
    monitor.register_containers(["CONT001"], BASE_TIME)

    events = monitor.check_stale(
        BASE_TIME + timedelta(seconds=14)
    )

    assert events == []
    assert monitor.active_stale_sensors == {}


def test_warning_emitted_at_stale_threshold():
    monitor = make_monitor()
    monitor.register_containers(["CONT001"], BASE_TIME)

    events = monitor.check_stale(
        BASE_TIME + timedelta(seconds=15)
    )

    assert len(events) == 1
    assert events[0]["anomaly_type"] == "SENSOR_STALE"
    assert events[0]["status"] == "NEW"
    assert events[0]["severity"] == "WARNING"
    assert events[0]["container_id"] == "CONT001"


def test_warning_is_not_repeated():
    monitor = make_monitor()
    monitor.register_containers(["CONT001"], BASE_TIME)

    first_events = monitor.check_stale(
        BASE_TIME + timedelta(seconds=15)
    )

    second_events = monitor.check_stale(
        BASE_TIME + timedelta(seconds=30)
    )

    assert len(first_events) == 1
    assert second_events == []
    assert len(monitor.history) == 1


def test_critical_escalation_at_threshold():
    monitor = make_monitor()
    monitor.register_containers(["CONT001"], BASE_TIME)

    warning_events = monitor.check_stale(
        BASE_TIME + timedelta(seconds=15)
    )

    critical_events = monitor.check_stale(
        BASE_TIME + timedelta(seconds=60)
    )

    assert warning_events[0]["severity"] == "WARNING"
    assert len(critical_events) == 1
    assert critical_events[0]["status"] == "ESCALATED"
    assert critical_events[0]["severity"] == "CRITICAL"


def test_direct_jump_to_critical_emits_warning_and_escalation():
    monitor = make_monitor()
    monitor.register_containers(["CONT001"], BASE_TIME)

    events = monitor.check_stale(
        BASE_TIME + timedelta(seconds=60)
    )

    assert len(events) == 2
    assert events[0]["status"] == "NEW"
    assert events[0]["severity"] == "WARNING"
    assert events[1]["status"] == "ESCALATED"
    assert events[1]["severity"] == "CRITICAL"


def test_critical_escalation_is_not_repeated():
    monitor = make_monitor()
    monitor.register_containers(["CONT001"], BASE_TIME)

    monitor.check_stale(
        BASE_TIME + timedelta(seconds=60)
    )

    events = monitor.check_stale(
        BASE_TIME + timedelta(seconds=90)
    )

    assert events == []
    assert len(monitor.history) == 2


def test_valid_telemetry_recovers_critical_stale_alert():
    monitor = make_monitor()
    monitor.register_containers(["CONT001"], BASE_TIME)

    monitor.check_stale(
        BASE_TIME + timedelta(seconds=60)
    )

    recovery_events = monitor.record_valid_event(
        make_event(
            "CONT001",
            BASE_TIME + timedelta(seconds=65),
        )
    )

    assert len(recovery_events) == 1
    assert recovery_events[0]["status"] == "RECOVERED"
    assert recovery_events[0]["severity"] == "CRITICAL"
    assert recovery_events[0]["container_id"] == "CONT001"
    assert recovery_events[0]["outage_duration_seconds"] == 65.0
    assert monitor.active_stale_sensors == {}


def test_valid_telemetry_recovers_warning_stale_alert():
    monitor = make_monitor()
    monitor.register_containers(["CONT001"], BASE_TIME)

    monitor.check_stale(
        BASE_TIME + timedelta(seconds=20)
    )

    recovery_events = monitor.record_valid_event(
        make_event(
            "CONT001",
            BASE_TIME + timedelta(seconds=21),
        )
    )

    assert len(recovery_events) == 1
    assert recovery_events[0]["status"] == "RECOVERED"
    assert recovery_events[0]["severity"] == "WARNING"


def test_containers_are_tracked_independently():
    monitor = make_monitor()
    monitor.register_containers(
        ["CONT001", "CONT002"],
        BASE_TIME,
    )

    monitor.record_valid_event(
        make_event(
            "CONT001",
            BASE_TIME + timedelta(seconds=10),
        )
    )

    events = monitor.check_stale(
        BASE_TIME + timedelta(seconds=15)
    )

    assert len(events) == 1
    assert events[0]["container_id"] == "CONT002"


def test_valid_event_must_have_increasing_timestamp():
    monitor = make_monitor()
    monitor.register_containers(["CONT001"], BASE_TIME)

    with pytest.raises(ValueError):
        monitor.record_valid_event(
            make_event("CONT001", BASE_TIME)
        )

    monitor.record_valid_event(
        make_event(
            "CONT001",
            BASE_TIME + timedelta(seconds=5),
        )
    )

    with pytest.raises(ValueError):
        monitor.record_valid_event(
            make_event(
                "CONT001",
                BASE_TIME + timedelta(seconds=4),
            )
        )


def test_naive_start_time_is_rejected():
    monitor = make_monitor()

    with pytest.raises(ValueError):
        monitor.register_containers(
            ["CONT001"],
            datetime(2026, 12, 7, 10, 0, 0),
        )


def test_critical_threshold_cannot_be_less_than_warning():
    with pytest.raises(ValueError):
        SensorFreshnessMonitor(
            warning_after_seconds=60,
            critical_after_seconds=15,
        )
