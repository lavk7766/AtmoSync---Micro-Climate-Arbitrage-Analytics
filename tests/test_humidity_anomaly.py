
from datetime import datetime, timedelta, timezone

import pytest

from simulator.product_reference import ProductReference
from simulator.humidity_anomaly import HumidityAnomalyMonitor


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


def make_event(timestamp, humidity=92.0, container_id="CONT001"):
    return {
        "container_id": container_id,
        "timestamp": timestamp.isoformat().replace("+00:00", "Z"),
        "humidity_pct": humidity,
    }


def test_first_high_reading_starts_breach_without_sustained_event(
    product_reference,
):
    monitor = HumidityAnomalyMonitor()

    assert monitor.process_event(
        make_event(START, humidity=97.0),
        product_reference,
    ) == []

    assert monitor.get_active_humidity_alert("CONT001") == {
        "parameter": "humidity_pct",
        "severity": "WARNING",
        "condition": "ABOVE_MAXIMUM",
        "observed_value": 97.0,
        "recommended_min": 90.0,
        "recommended_max": 95.0,
    }


def test_first_low_reading_starts_breach(product_reference):
    monitor = HumidityAnomalyMonitor()

    assert monitor.process_event(
        make_event(START, humidity=85.0),
        product_reference,
    ) == []

    alert = monitor.get_active_humidity_alert("CONT001")

    assert alert["condition"] == "BELOW_MINIMUM"
    assert alert["observed_value"] == 85.0


@pytest.mark.parametrize(
    ("humidity", "expected_type"),
    [
        (97.0, "HUMIDITY_HIGH_SUSTAINED"),
        (85.0, "HUMIDITY_LOW_SUSTAINED"),
    ],
)
def test_sustained_humidity_breach_emits_once(
    product_reference,
    humidity,
    expected_type,
):
    monitor = HumidityAnomalyMonitor(
        sustained_duration_seconds=60,
    )

    emitted = []

    for index in range(13):
        emitted.extend(
            monitor.process_event(
                make_event(
                    START + timedelta(seconds=5 * index),
                    humidity=humidity,
                ),
                product_reference,
            )
        )

    sustained = [
        item for item in emitted
        if item["status"] == "SUSTAINED"
    ]

    assert len(sustained) == 1
    assert sustained[0]["anomaly_type"] == expected_type
    assert sustained[0]["duration_seconds"] == 60.0
    assert sustained[0]["observation_count"] == 13


def test_short_humidity_excursion_does_not_become_sustained(
    product_reference,
):
    monitor = HumidityAnomalyMonitor(
        sustained_duration_seconds=60,
    )

    for index in range(6):
        events = monitor.process_event(
            make_event(
                START + timedelta(seconds=5 * index),
                humidity=97.0,
            ),
            product_reference,
        )

    assert not [
        item for item in events
        if item["status"] == "SUSTAINED"
    ]


def test_high_humidity_recovery_requires_hysteresis(
    product_reference,
):
    monitor = HumidityAnomalyMonitor(
        recovery_hysteresis_pct=1.0,
    )

    monitor.process_event(
        make_event(START, humidity=97.0),
        product_reference,
    )

    # Inside the product range, but not sufficiently far inside.
    monitor.process_event(
        make_event(START + timedelta(seconds=5), humidity=94.5),
        product_reference,
    )

    assert monitor.get_active_humidity_alert("CONT001") is not None

    # At least one percentage point below the upper boundary.
    recovered = monitor.process_event(
        make_event(START + timedelta(seconds=10), humidity=94.0),
        product_reference,
    )

    assert monitor.get_active_humidity_alert("CONT001") is None


def test_low_humidity_recovery_requires_hysteresis(
    product_reference,
):
    monitor = HumidityAnomalyMonitor(
        recovery_hysteresis_pct=1.0,
    )

    monitor.process_event(
        make_event(START, humidity=88.0),
        product_reference,
    )

    monitor.process_event(
        make_event(START + timedelta(seconds=5), humidity=90.5),
        product_reference,
    )

    assert monitor.get_active_humidity_alert("CONT001") is not None

    monitor.process_event(
        make_event(START + timedelta(seconds=10), humidity=91.0),
        product_reference,
    )

    assert monitor.get_active_humidity_alert("CONT001") is None


def test_sustained_humidity_recovers_after_hysteresis(
    product_reference,
):
    monitor = HumidityAnomalyMonitor(
        sustained_duration_seconds=10,
        recovery_hysteresis_pct=1.0,
    )

    for offset in (0, 5, 10):
        events = monitor.process_event(
            make_event(
                START + timedelta(seconds=offset),
                humidity=97.0,
            ),
            product_reference,
        )

    assert any(
        item["status"] == "SUSTAINED"
        for item in events
    )

    recovered = monitor.process_event(
        make_event(
            START + timedelta(seconds=15),
            humidity=94.0,
        ),
        product_reference,
    )

    assert len(recovered) == 1
    assert recovered[0]["status"] == "RECOVERED"
    assert recovered[0]["anomaly_type"] == "HUMIDITY_HIGH_SUSTAINED"
    assert recovered[0]["recovery_hysteresis_pct"] == 1.0

    assert monitor.get_active_humidity_alert("CONT001") is None


def test_time_inside_hysteresis_band_does_not_count_as_sustained(
    product_reference,
):
    monitor = HumidityAnomalyMonitor(
        sustained_duration_seconds=10,
        recovery_hysteresis_pct=1.0,
    )

    monitor.process_event(
        make_event(START, humidity=97.0),
        product_reference,
    )

    # Inside the product range, but still inside the recovery band.
    monitor.process_event(
        make_event(
            START + timedelta(seconds=5),
            humidity=94.5,
        ),
        product_reference,
    )

    # New continuous breach begins at +10 seconds.
    for offset in (10, 15):
        events = monitor.process_event(
            make_event(
                START + timedelta(seconds=offset),
                humidity=97.0,
            ),
            product_reference,
        )

    assert not [
        item for item in events
        if item["status"] == "SUSTAINED"
    ]

    events = monitor.process_event(
        make_event(
            START + timedelta(seconds=20),
            humidity=97.0,
        ),
        product_reference,
    )

    assert any(
        item["status"] == "SUSTAINED"
        for item in events
    )


def test_telemetry_gap_resets_unsustained_humidity_timer(
    product_reference,
):
    monitor = HumidityAnomalyMonitor(
        sustained_duration_seconds=60,
        max_telemetry_gap_seconds=10,
    )

    monitor.process_event(
        make_event(START, humidity=97.0),
        product_reference,
    )

    # This 15-second gap starts a new continuity window.
    gap_result = monitor.process_event(
        make_event(
            START + timedelta(seconds=15),
            humidity=97.0,
        ),
        product_reference,
    )

    assert gap_result == []

    # Only 55 seconds have elapsed since the reset.
    for offset in range(20, 71, 5):
        events = monitor.process_event(
            make_event(
                START + timedelta(seconds=offset),
                humidity=97.0,
            ),
            product_reference,
        )

    assert not [
        item for item in events
        if item["status"] == "SUSTAINED"
    ]

    sustained = monitor.process_event(
        make_event(
            START + timedelta(seconds=75),
            humidity=97.0,
        ),
        product_reference,
    )

    assert any(
        item["status"] == "SUSTAINED"
        for item in sustained
    )


def test_telemetry_gap_interrupts_sustained_humidity_episode(
    product_reference,
):
    monitor = HumidityAnomalyMonitor(
        sustained_duration_seconds=10,
        max_telemetry_gap_seconds=10,
    )

    for offset in (0, 5, 10):
        events = monitor.process_event(
            make_event(
                START + timedelta(seconds=offset),
                humidity=97.0,
            ),
            product_reference,
        )

    assert any(
        item["status"] == "SUSTAINED"
        for item in events
    )

    interrupted = monitor.process_event(
        make_event(
            START + timedelta(seconds=25),
            humidity=97.0,
        ),
        product_reference,
    )

    assert any(
        item["status"] == "INTERRUPTED"
        for item in interrupted
    )

    renewed = monitor.process_event(
        make_event(
            START + timedelta(seconds=35),
            humidity=97.0,
        ),
        product_reference,
    )

    assert any(
        item["status"] == "SUSTAINED"
        for item in renewed
    )


def test_containers_are_tracked_independently(product_reference):
    monitor = HumidityAnomalyMonitor(
        sustained_duration_seconds=5,
    )

    monitor.process_event(
        make_event(START, humidity=97.0, container_id="CONT001"),
        product_reference,
    )

    monitor.process_event(
        make_event(START, humidity=92.0, container_id="CONT002"),
        product_reference,
    )

    events = monitor.process_event(
        make_event(
            START + timedelta(seconds=5),
            humidity=97.0,
            container_id="CONT001",
        ),
        product_reference,
    )

    assert len(events) == 1
    assert events[0]["container_id"] == "CONT001"
    assert monitor.get_active_humidity_alert("CONT002") is None


def test_product_reference_change_recovers_old_sustained_breach(
    product_reference,
):
    monitor = HumidityAnomalyMonitor(
        sustained_duration_seconds=5,
    )

    monitor.process_event(
        make_event(START, humidity=97.0),
        product_reference,
    )

    sustained = monitor.process_event(
        make_event(
            START + timedelta(seconds=5),
            humidity=97.0,
        ),
        product_reference,
    )

    assert any(
        item["status"] == "SUSTAINED"
        for item in sustained
    )

    new_reference = ProductReference(
        product_name="Banana",
        product_stage_or_variety="Green",
        recommended_temp_min_c=13.0,
        recommended_temp_max_c=14.0,
        best_temp_c=13.5,
        humidity_min_pct=90.0,
        humidity_max_pct=98.0,
        shelf_life_min_hours=100.0,
        shelf_life_max_hours=200.0,
        data_source="Test fixture",
    )

    transitions = monitor.process_event(
        make_event(
            START + timedelta(seconds=10),
            humidity=97.0,
        ),
        new_reference,
    )

    assert any(
        item["status"] == "RECOVERED"
        and item["recovery_reason"] == "PRODUCT_REFERENCE_CHANGED"
        for item in transitions
    )

    assert monitor.get_active_humidity_alert("CONT001") is None


def test_zero_width_humidity_range_uses_zero_recovery_hysteresis():
    reference = ProductReference(
        product_name="Guava",
        product_stage_or_variety="Fresh",
        recommended_temp_min_c=5.0,
        recommended_temp_max_c=10.0,
        best_temp_c=7.5,
        humidity_min_pct=90.0,
        humidity_max_pct=90.0,
        shelf_life_min_hours=100.0,
        shelf_life_max_hours=200.0,
        data_source="Test fixture",
    )

    monitor = HumidityAnomalyMonitor(
        recovery_hysteresis_pct=1.0,
    )

    monitor.process_event(
        make_event(START, humidity=91.0),
        reference,
    )

    monitor.process_event(
        make_event(
            START + timedelta(seconds=5),
            humidity=90.0,
        ),
        reference,
    )

    assert monitor.get_active_humidity_alert("CONT001") is None


def test_out_of_order_or_duplicate_timestamp_is_rejected(
    product_reference,
):
    monitor = HumidityAnomalyMonitor()

    monitor.process_event(
        make_event(START, humidity=92.0),
        product_reference,
    )

    with pytest.raises(ValueError, match="increase strictly"):
        monitor.process_event(
            make_event(START, humidity=97.0),
            product_reference,
        )

    with pytest.raises(ValueError, match="increase strictly"):
        monitor.process_event(
            make_event(
                START - timedelta(seconds=5),
                humidity=97.0,
            ),
            product_reference,
        )


def test_naive_timestamp_is_rejected(product_reference):
    monitor = HumidityAnomalyMonitor()

    with pytest.raises(ValueError, match="include a timezone"):
        monitor.process_event(
            {
                "container_id": "CONT001",
                "timestamp": "2026-12-04T10:00:00",
                "humidity_pct": 97.0,
            },
            product_reference,
        )


@pytest.mark.parametrize(
    "humidity",
    [None, "humid", True, -1.0, 101.0, float("nan"), float("inf")],
)
def test_invalid_humidity_is_rejected(product_reference, humidity):
    monitor = HumidityAnomalyMonitor()

    with pytest.raises(ValueError, match="humidity_pct"):
        monitor.process_event(
            make_event(START, humidity=humidity),
            product_reference,
        )


def test_invalid_monitor_configuration_is_rejected():
    with pytest.raises(ValueError, match="sustained_duration_seconds"):
        HumidityAnomalyMonitor(sustained_duration_seconds=0)

    with pytest.raises(ValueError, match="recovery_hysteresis_pct"):
        HumidityAnomalyMonitor(recovery_hysteresis_pct=-0.1)

    with pytest.raises(ValueError, match="max_telemetry_gap_seconds"):
        HumidityAnomalyMonitor(max_telemetry_gap_seconds=float("inf"))