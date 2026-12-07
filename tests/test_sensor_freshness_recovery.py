from datetime import datetime, timedelta, timezone

import pytest

from simulator.sensor_freshness import SensorFreshnessMonitor


BASE_TIME = datetime(
    2026, 12, 7, 10, 0, 0, tzinfo=timezone.utc
)


def make_monitor():
    return SensorFreshnessMonitor(
        warning_after_seconds=15,
        critical_after_seconds=60,
    )


def make_episode(
    status="NEW",
    severity="WARNING",
):
    return {
        "container_id": "CONT001",
        "parameter": "sensor_freshness",
        "alert_type": "SENSOR_STALE",
        "status": status,
        "severity": severity,
        "condition": "NO_VALID_TELEMETRY",
        "first_seen_at": (
            BASE_TIME + timedelta(seconds=15)
        ).isoformat(),
        "last_seen_at": BASE_TIME.isoformat(),
    }


def test_restore_last_seen_preserves_previous_telemetry_timestamp():
    monitor = make_monitor()

    restored = monitor.restore_last_seen({
        "CONT001": BASE_TIME,
        "CONT002": BASE_TIME - timedelta(seconds=5),
    })

    assert restored == 2

    # CONT002 has already crossed its 15-second threshold.
    first_events = monitor.check_stale(
        BASE_TIME + timedelta(seconds=14)
    )

    assert len(first_events) == 1
    assert first_events[0]["container_id"] == "CONT002"
    assert first_events[0]["severity"] == "WARNING"

    # CONT001 reaches its own threshold at 15 seconds.
    second_events = monitor.check_stale(
        BASE_TIME + timedelta(seconds=15)
    )

    assert len(second_events) == 1
    assert second_events[0]["container_id"] == "CONT001"
    assert second_events[0]["severity"] == "WARNING"

def test_restored_warning_is_not_emitted_again():
    monitor = make_monitor()
    monitor.restore_last_seen({"CONT001": BASE_TIME})

    restored = monitor.restore_active_stale_sensors([
        make_episode("NEW", "WARNING")
    ])

    assert restored == 1

    # Already stale, but the warning exists in persisted history.
    assert monitor.check_stale(
        BASE_TIME + timedelta(seconds=30)
    ) == []

    assert monitor.active_stale_sensors["CONT001"]["severity"] == (
        "WARNING"
    )


def test_restored_warning_escalates_to_critical():
    monitor = make_monitor()
    monitor.restore_last_seen({"CONT001": BASE_TIME})

    monitor.restore_active_stale_sensors([
        make_episode("NEW", "WARNING")
    ])

    events = monitor.check_stale(
        BASE_TIME + timedelta(seconds=60)
    )

    assert len(events) == 1
    assert events[0]["status"] == "ESCALATED"
    assert events[0]["severity"] == "CRITICAL"


def test_restored_critical_alert_does_not_escalate_twice():
    monitor = make_monitor()
    monitor.restore_last_seen({"CONT001": BASE_TIME})

    monitor.restore_active_stale_sensors([
        make_episode("ESCALATED", "CRITICAL")
    ])

    events = monitor.check_stale(
        BASE_TIME + timedelta(seconds=90)
    )

    assert events == []


def test_valid_telemetry_recovers_restored_stale_alert():
    monitor = make_monitor()
    monitor.restore_last_seen({"CONT001": BASE_TIME})

    monitor.restore_active_stale_sensors([
        make_episode("ESCALATED", "CRITICAL")
    ])

    recovery = monitor.record_valid_event({
        "container_id": "CONT001",
        "timestamp": (
            BASE_TIME + timedelta(seconds=65)
        ).isoformat(),
    })

    assert len(recovery) == 1
    assert recovery[0]["status"] == "RECOVERED"
    assert recovery[0]["severity"] == "CRITICAL"
    assert monitor.active_stale_sensors == {}


def test_restored_last_seen_updates_only_with_newer_timestamp():
    monitor = make_monitor()

    monitor.restore_last_seen({
        "CONT001": BASE_TIME + timedelta(seconds=10)
    })

    monitor.restore_active_stale_sensors([
        make_episode("NEW", "WARNING")
    ])

    # The alert event's last_seen_at is older than the telemetry
    # timestamp already restored, so it must not move backwards.
    assert monitor._last_seen_at["CONT001"] == (
        BASE_TIME + timedelta(seconds=10)
    )


def test_invalid_restored_severity_is_rejected():
    monitor = make_monitor()

    with pytest.raises(ValueError, match="severity"):
        monitor.restore_active_stale_sensors([
            make_episode("NEW", "INFO")
        ])


def test_invalid_last_seen_timestamp_is_rejected():
    monitor = make_monitor()

    with pytest.raises(ValueError):
        monitor.restore_last_seen({
            "CONT001": "not-a-timestamp"
        })