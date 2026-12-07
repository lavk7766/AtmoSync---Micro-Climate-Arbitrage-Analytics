from datetime import datetime, timedelta, timezone

import pytest

from simulator.product_reference import ProductReference
from simulator.temperature_anomaly import TemperatureAnomalyMonitor
from simulator.humidity_anomaly import HumidityAnomalyMonitor


START = datetime(2026, 12, 7, 10, 0, tzinfo=timezone.utc)
RESTART = START + timedelta(hours=2)


@pytest.fixture
def product_reference():
    return ProductReference(
        product_name="Apple",
        product_stage_or_variety="Fresh",
        recommended_temp_min_c=-1.0,
        recommended_temp_max_c=4.0,
        best_temp_c=2.0,
        humidity_min_pct=90.0,
        humidity_max_pct=95.0,
        shelf_life_min_hours=120.0,
        shelf_life_max_hours=240.0,
        data_source="Test fixture",
    )


def make_episode(parameter, status="SUSTAINED", severity="WARNING"):
    temperature = parameter == "temperature_c"

    return {
        "container_id": "CONT001",
        "parameter": parameter,
        "alert_type": (
            "TEMP_HIGH" if temperature else "HUMIDITY_HIGH"
        ),
        "status": status,
        "severity": severity,
        "condition": "ABOVE_MAXIMUM",
        "first_seen_at": START.isoformat(),
        "last_seen_at": (
            START + timedelta(seconds=60)
        ).isoformat(),
        "observed_value": 5.0 if temperature else 97.0,
        "recommended_min": -1.0 if temperature else 90.0,
        "recommended_max": 4.0 if temperature else 95.0,
    }


def make_event(parameter, timestamp):
    return {
        "container_id": "CONT001",
        "timestamp": timestamp.isoformat(),
        "temperature_c": 5.0,
        "humidity_pct": 97.0,
    }



@pytest.mark.parametrize(
    ("parameter", "monitor_class"),
    [
        ("temperature_c", TemperatureAnomalyMonitor),
        ("humidity_pct", HumidityAnomalyMonitor),
    ],
)
def test_restored_sustained_warning_does_not_repeat(
    parameter,
    monitor_class,
    product_reference,
):
    monitor = monitor_class(
        sustained_duration_seconds=10,
        critical_duration_seconds=20,
    )

    restored = monitor.restore_active_breaches(
        [make_episode(parameter, "SUSTAINED", "WARNING")],
        {"CONT001": product_reference},
        RESTART,
    )

    assert restored == 1

    first_events = monitor.process_event(
        make_event(parameter, RESTART + timedelta(seconds=5)),
        product_reference,
    )

    assert not [
        event for event in first_events
        if event["status"] == "SUSTAINED"
    ]

    # Continue at five-second intervals to avoid a telemetry gap.
    subsequent_events = []

    for seconds in (10, 15, 20):
        subsequent_events.extend(
            monitor.process_event(
                make_event(
                    parameter,
                    RESTART + timedelta(seconds=seconds),
                ),
                product_reference,
            )
        )

    escalations = [
        event for event in subsequent_events
        if event["status"] == "ESCALATED"
    ]

    assert len(escalations) == 1
    assert escalations[0]["severity"] == "CRITICAL"


@pytest.mark.parametrize(
    ("parameter", "monitor_class"),
    [
        ("temperature_c", TemperatureAnomalyMonitor),
        ("humidity_pct", HumidityAnomalyMonitor),
    ],
)
def test_restored_critical_alert_does_not_escalate_again(
    parameter,
    monitor_class,
    product_reference,
):
    monitor = monitor_class()

    monitor.restore_active_breaches(
        [make_episode(parameter, "ESCALATED", "CRITICAL")],
        {"CONT001": product_reference},
        RESTART,
    )

    events = monitor.process_event(
        make_event(parameter, RESTART + timedelta(seconds=5)),
        product_reference,
    )

    assert events == []
@pytest.mark.parametrize(
    ("parameter", "monitor_class"),
    [
        ("temperature_c", TemperatureAnomalyMonitor),
        ("humidity_pct", HumidityAnomalyMonitor),
    ],
)
def test_restored_initial_warning_restarts_sustained_timer(
    parameter,
    monitor_class,
    product_reference,
):
    monitor = monitor_class(
        sustained_duration_seconds=10,
        critical_duration_seconds=20,
    )

    monitor.restore_active_breaches(
        [make_episode(parameter, "NEW", "WARNING")],
        {"CONT001": product_reference},
        RESTART,
    )

    early_events = monitor.process_event(
        make_event(parameter, RESTART + timedelta(seconds=5)),
        product_reference,
    )

    assert early_events == []

    sustained_events = monitor.process_event(
        make_event(parameter, RESTART + timedelta(seconds=10)),
        product_reference,
    )

    assert len(sustained_events) == 1
    assert sustained_events[0]["status"] == "SUSTAINED"
    assert sustained_events[0]["severity"] == "WARNING"