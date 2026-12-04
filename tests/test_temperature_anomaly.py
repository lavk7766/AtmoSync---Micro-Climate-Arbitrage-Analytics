from datetime import datetime, timedelta, timezone

import pytest

from simulator.product_reference import ProductReference
from simulator.temperature_anomaly import TemperatureAnomalyMonitor


START = datetime(2026, 12, 4, 10, 0, tzinfo=timezone.utc)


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


def make_event(timestamp, temperature=2.0, container_id="CONT001"):
    return {
        "container_id": container_id,
        "timestamp": timestamp.isoformat().replace("+00:00", "Z"),
        "temperature_c": temperature,
    }


def test_first_high_reading_starts_breach_without_sustained_event(product_reference):
    monitor = TemperatureAnomalyMonitor()

    assert monitor.process_event(
        make_event(START, temperature=5.0), product_reference
    ) == []

    assert monitor.get_active_temperature_alert("CONT001") == {
        "parameter": "temperature_c",
        "severity": "WARNING",
        "condition": "ABOVE_MAXIMUM",
        "observed_value": 5.0,
        "recommended_min": -1.0,
        "recommended_max": 4.0,
    }


def test_sustained_event_emits_once_after_configured_duration(product_reference):
    monitor = TemperatureAnomalyMonitor(sustained_duration_seconds=60)
    emitted = []

    for index in range(13):
        emitted.extend(monitor.process_event(
            make_event(START + timedelta(seconds=5 * index), temperature=5.0),
            product_reference,
        ))

    sustained = [item for item in emitted if item["status"] == "SUSTAINED"]
    assert len(sustained) == 1
    assert sustained[0]["anomaly_type"] == "TEMP_HIGH_SUSTAINED"
    assert sustained[0]["duration_seconds"] == 60.0
    assert sustained[0]["observation_count"] == 13

    next_events = monitor.process_event(
        make_event(START + timedelta(seconds=65), temperature=5.2),
        product_reference,
    )
    assert not [item for item in next_events if item["status"] == "SUSTAINED"]


def test_short_excursion_does_not_become_sustained(product_reference):
    monitor = TemperatureAnomalyMonitor(sustained_duration_seconds=60)

    for index in range(12):
        events = monitor.process_event(
            make_event(START + timedelta(seconds=5 * index), temperature=5.0),
            product_reference,
        )
    assert events == []

    # 3.4 C is at least 0.5 C inside the upper limit of 4 C.
    recovered = monitor.process_event(
        make_event(START + timedelta(seconds=60), temperature=3.4),
        product_reference,
    )
    assert recovered == []
    assert monitor.get_active_temperature_alert("CONT001") is None


def test_recovery_hysteresis_keeps_alert_active_until_margin_is_met(product_reference):
    monitor = TemperatureAnomalyMonitor(recovery_hysteresis_c=0.5)
    monitor.process_event(make_event(START, temperature=5.0), product_reference)

    still_active = monitor.process_event(
        make_event(START + timedelta(seconds=5), temperature=3.8),
        product_reference,
    )
    assert still_active == []
    assert monitor.get_active_temperature_alert("CONT001") is not None

    monitor.process_event(
        make_event(START + timedelta(seconds=10), temperature=3.5),
        product_reference,
    )
    assert monitor.get_active_temperature_alert("CONT001") is None


def test_sustained_anomaly_recovers_only_after_hysteresis(product_reference):
    monitor = TemperatureAnomalyMonitor(sustained_duration_seconds=10)
    for index in range(3):
        events = monitor.process_event(
            make_event(START + timedelta(seconds=5 * index), temperature=5.0),
            product_reference,
        )
    assert any(item["status"] == "SUSTAINED" for item in events)

    returned_to_range = monitor.process_event(
        make_event(START + timedelta(seconds=15), temperature=3.8),
        product_reference,
    )
    assert len(returned_to_range) == 1
    assert returned_to_range[0]["status"] == "RECOVERED"
    assert (
        returned_to_range[0]["recovery_reason"]
        == "TEMPERATURE_RETURNED_TO_PRODUCT_RANGE"
    )
    # Sustained condition is cleared, but lifecycle hysteresis still latches
    # the threshold alert until the reading reaches 3.5 C.
    assert monitor.get_active_temperature_alert("CONT001") is not None

    fully_recovered = monitor.process_event(
        make_event(START + timedelta(seconds=20), temperature=3.5),
        product_reference,
    )
    assert fully_recovered == []
    assert monitor.get_active_temperature_alert("CONT001") is None


def test_time_inside_hysteresis_band_does_not_count_as_sustained_breach(
    product_reference,
):
    monitor = TemperatureAnomalyMonitor(sustained_duration_seconds=10)
    monitor.process_event(make_event(START, temperature=5.0), product_reference)

    # Return inside the product range but not far enough to clear the alert.
    monitor.process_event(
        make_event(START + timedelta(seconds=5), temperature=3.8),
        product_reference,
    )
    assert monitor.get_active_temperature_alert("CONT001") is not None

    # A new continuous out-of-range run starts at +10 seconds.
    for offset in (10, 15):
        events = monitor.process_event(
            make_event(START + timedelta(seconds=offset), temperature=5.0),
            product_reference,
        )
    assert not [item for item in events if item["status"] == "SUSTAINED"]

    events = monitor.process_event(
        make_event(START + timedelta(seconds=20), temperature=5.0),
        product_reference,
    )
    assert any(item["status"] == "SUSTAINED" for item in events)


def test_low_temperature_breach_uses_lower_recovery_margin(product_reference):
    monitor = TemperatureAnomalyMonitor(recovery_hysteresis_c=0.5)
    monitor.process_event(make_event(START, temperature=-2.0), product_reference)

    monitor.process_event(
        make_event(START + timedelta(seconds=5), temperature=-0.8),
        product_reference,
    )
    assert monitor.get_active_temperature_alert("CONT001") is not None

    monitor.process_event(
        make_event(START + timedelta(seconds=10), temperature=-0.5),
        product_reference,
    )
    assert monitor.get_active_temperature_alert("CONT001") is None


def test_telemetry_gap_is_reported_and_resets_unsustained_timer(product_reference):
    monitor = TemperatureAnomalyMonitor(
        sustained_duration_seconds=60,
        max_telemetry_gap_seconds=10,
    )
    monitor.process_event(make_event(START, temperature=5.0), product_reference)

    gap_events = monitor.process_event(
        make_event(START + timedelta(seconds=15), temperature=5.0),
        product_reference,
    )
    assert len(gap_events) == 1
    assert gap_events[0]["anomaly_type"] == "TEMP_DATA_QUALITY"
    assert gap_events[0]["condition"] == "TELEMETRY_GAP"
    assert gap_events[0]["gap_seconds"] == 15.0

    # The timer restarted at +15s, so +70s is only 55s into the new streak.
    for offset in range(20, 71, 5):
        events = monitor.process_event(
            make_event(START + timedelta(seconds=offset), temperature=5.0),
            product_reference,
        )
    assert not [item for item in events if item["status"] == "SUSTAINED"]

    sustained = monitor.process_event(
        make_event(START + timedelta(seconds=75), temperature=5.0),
        product_reference,
    )
    assert any(item["status"] == "SUSTAINED" for item in sustained)


def test_telemetry_gap_interrupts_previously_sustained_episode(product_reference):
    monitor = TemperatureAnomalyMonitor(
        sustained_duration_seconds=10,
        max_telemetry_gap_seconds=10,
    )
    for offset in (0, 5, 10):
        events = monitor.process_event(
            make_event(START + timedelta(seconds=offset), temperature=5.0),
            product_reference,
        )
    assert any(item["status"] == "SUSTAINED" for item in events)

    interrupted = monitor.process_event(
        make_event(START + timedelta(seconds=25), temperature=5.0),
        product_reference,
    )
    assert any(item["status"] == "INTERRUPTED" for item in interrupted)
    assert any(item["anomaly_type"] == "TEMP_DATA_QUALITY" for item in interrupted)

    monitor.process_event(
        make_event(START + timedelta(seconds=30), temperature=5.0),
        product_reference,
    )
    renewed = monitor.process_event(
        make_event(START + timedelta(seconds=35), temperature=5.0),
        product_reference,
    )
    assert any(item["status"] == "SUSTAINED" for item in renewed)


def test_containers_are_tracked_independently(product_reference):
    monitor = TemperatureAnomalyMonitor(sustained_duration_seconds=5)
    monitor.process_event(
        make_event(START, temperature=5.0, container_id="CONT001"),
        product_reference,
    )
    monitor.process_event(
        make_event(START, temperature=2.0, container_id="CONT002"),
        product_reference,
    )

    events = monitor.process_event(
        make_event(START + timedelta(seconds=5), temperature=5.0,
                   container_id="CONT001"),
        product_reference,
    )
    assert len(events) == 1
    assert events[0]["container_id"] == "CONT001"
    assert monitor.get_active_temperature_alert("CONT002") is None


def test_out_of_order_or_duplicate_timestamp_is_rejected(product_reference):
    monitor = TemperatureAnomalyMonitor()
    monitor.process_event(make_event(START), product_reference)

    with pytest.raises(ValueError, match="increase strictly"):
        monitor.process_event(make_event(START), product_reference)

    with pytest.raises(ValueError, match="increase strictly"):
        monitor.process_event(
            make_event(START - timedelta(seconds=5)), product_reference
        )


def test_naive_timestamp_is_rejected(product_reference):
    monitor = TemperatureAnomalyMonitor()
    with pytest.raises(ValueError, match="include a timezone"):
        monitor.process_event(
            {"container_id": "CONT001", "timestamp": "2026-12-04T10:00:00",
             "temperature_c": 5.0},
            product_reference,
        )


@pytest.mark.parametrize("temperature", [None, "warm", True, float("nan"), float("inf")])
def test_invalid_temperature_is_rejected(product_reference, temperature):
    monitor = TemperatureAnomalyMonitor()
    with pytest.raises(ValueError, match="temperature_c"):
        monitor.process_event(make_event(START, temperature), product_reference)


def test_optional_rate_of_change_detection_is_disabled_by_default(product_reference):
    monitor = TemperatureAnomalyMonitor()
    monitor.process_event(make_event(START, temperature=2.0), product_reference)
    events = monitor.process_event(
        make_event(START + timedelta(seconds=5), temperature=20.0),
        product_reference,
    )
    assert not [item for item in events if item["anomaly_type"] == "TEMP_RATE_OF_CHANGE"]


def test_configured_rate_of_change_emits_once_per_excursion(product_reference):
    monitor = TemperatureAnomalyMonitor(
        max_rate_of_change_c_per_second=0.1
    )
    monitor.process_event(make_event(START, temperature=2.0), product_reference)

    events = monitor.process_event(
        make_event(START + timedelta(seconds=5), temperature=3.0),
        product_reference,
    )
    assert len(events) == 1
    assert events[0]["anomaly_type"] == "TEMP_RATE_OF_CHANGE"

    repeated = monitor.process_event(
        make_event(START + timedelta(seconds=10), temperature=4.0),
        product_reference,
    )
    assert not [item for item in repeated if item["anomaly_type"] == "TEMP_RATE_OF_CHANGE"]


def test_monitor_configuration_is_validated():
    with pytest.raises(ValueError, match="sustained_duration_seconds"):
        TemperatureAnomalyMonitor(sustained_duration_seconds=0)
    with pytest.raises(ValueError, match="recovery_hysteresis_c"):
        TemperatureAnomalyMonitor(recovery_hysteresis_c=-0.1)
    with pytest.raises(ValueError, match="max_telemetry_gap_seconds"):
        TemperatureAnomalyMonitor(max_telemetry_gap_seconds=float("inf"))
def test_rate_of_change_rearms_after_telemetry_gap(product_reference):
    monitor = TemperatureAnomalyMonitor(
        max_rate_of_change_c_per_second=0.1,
        max_telemetry_gap_seconds=10,
    )

    monitor.process_event(
        make_event(START, temperature=2.0),
        product_reference,
    )

    first = monitor.process_event(
        make_event(START + timedelta(seconds=5), temperature=3.0),
        product_reference,
    )

    assert any(
        item["anomaly_type"] == "TEMP_RATE_OF_CHANGE"
        for item in first
    )

    gap = monitor.process_event(
        make_event(START + timedelta(seconds=20), temperature=4.0),
        product_reference,
    )

    assert any(
        item["anomaly_type"] == "TEMP_DATA_QUALITY"
        for item in gap
    )

    renewed = monitor.process_event(
        make_event(START + timedelta(seconds=25), temperature=5.0),
        product_reference,
    )

    assert any(
        item["anomaly_type"] == "TEMP_RATE_OF_CHANGE"
        for item in renewed
    )