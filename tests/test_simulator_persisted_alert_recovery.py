from datetime import datetime, timedelta, timezone

import simulator.sensor_simulator as simulator

from simulator.alert_event_manager import AlertEventManager
from simulator.alert_lifecycle import AlertLifecycleManager
from simulator.humidity_anomaly import HumidityAnomalyMonitor
from simulator.product_reference import ProductReference
from simulator.sensor_freshness import SensorFreshnessMonitor
from simulator.temperature_anomaly import TemperatureAnomalyMonitor


BASE_TIME = datetime(
    2026, 12, 7, 10, 0, tzinfo=timezone.utc
)


def make_product_reference():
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


def make_episode(
    episode_id,
    parameter,
    alert_type,
    status,
    severity,
    condition,
    observed_value,
    recommended_min,
    recommended_max,
):
    return {
        "episode_id": episode_id,
        "container_id": "CONT001",
        "parameter": parameter,
        "alert_type": alert_type,
        "status": status,
        "severity": severity,
        "condition": condition,
        "first_seen_at": BASE_TIME.isoformat(),
        "last_seen_at": BASE_TIME.isoformat(),
        "observed_value": observed_value,
        "recommended_min": recommended_min,
        "recommended_max": recommended_max,
    }


def test_simulator_restores_all_persisted_alert_state(monkeypatch):
    episodes = [
        make_episode(
            "EP-TEMP-001",
            "temperature_c",
            "TEMP_HIGH",
            "SUSTAINED",
            "WARNING",
            "ABOVE_MAXIMUM",
            5.0,
            -1.0,
            4.0,
        ),
        make_episode(
            "EP-HUM-001",
            "humidity_pct",
            "HUMIDITY_HIGH",
            "NEW",
            "WARNING",
            "ABOVE_MAXIMUM",
            97.0,
            90.0,
            95.0,
        ),
        make_episode(
            "EP-STALE-001",
            "sensor_freshness",
            "SENSOR_STALE",
            "NEW",
            "WARNING",
            "NO_VALID_TELEMETRY",
            None,
            None,
            None,
        ),
    ]

    last_seen = {
        "CONT001": BASE_TIME,
    }

    monkeypatch.setattr(
        simulator,
        "load_active_alert_episodes",
        lambda: episodes,
    )

    monkeypatch.setattr(
        simulator,
        "load_last_valid_telemetry_timestamps",
        lambda: last_seen,
    )

    product_reference = make_product_reference()

    alert_lifecycle = AlertLifecycleManager()
    alert_event_manager = AlertEventManager(
        simulator_run_id="RESTART-RUN"
    )

    temperature_monitor = TemperatureAnomalyMonitor()
    humidity_monitor = HumidityAnomalyMonitor()

    freshness_monitor = SensorFreshnessMonitor(
        warning_after_seconds=15,
        critical_after_seconds=60,
    )

    restarted_at = BASE_TIME + timedelta(seconds=90)

    summary = simulator.restore_persisted_alert_state(
        containers=["CONT001", "CONT002"],
        product_references={
            "CONT001": product_reference,
        },
        alert_lifecycle=alert_lifecycle,
        alert_event_manager=alert_event_manager,
        temperature_anomaly_monitor=temperature_monitor,
        humidity_anomaly_monitor=humidity_monitor,
        sensor_freshness_monitor=freshness_monitor,
        restored_at=restarted_at,
    )

    assert summary == {
        "active_episodes": 3,
        "lifecycle_alerts": 2,
        "temperature_breaches": 1,
        "humidity_breaches": 1,
        "telemetry_timestamps": 1,
        "stale_sensor_alerts": 1,
    }

    active_episodes = alert_event_manager.active_episodes

    assert active_episodes[
        ("CONT001", "temperature_c", "TEMP_HIGH")
    ]["episode_id"] == "EP-TEMP-001"

    assert active_episodes[
        ("CONT001", "humidity_pct", "HUMIDITY_HIGH")
    ]["episode_id"] == "EP-HUM-001"

    assert active_episodes[
        ("CONT001", "sensor_freshness", "SENSOR_STALE")
    ]["episode_id"] == "EP-STALE-001"

    assert set(alert_lifecycle.active_alerts) == {
        ("CONT001", "temperature_c"),
        ("CONT001", "humidity_pct"),
    }

    assert temperature_monitor.get_active_temperature_alert(
        "CONT001"
    ) is not None

    assert humidity_monitor.get_active_humidity_alert(
        "CONT001"
    ) is not None

    assert freshness_monitor.active_stale_sensors[
        "CONT001"
    ]["severity"] == "WARNING"

    assert freshness_monitor._last_seen_at["CONT001"] == BASE_TIME

    # CONT002 has no persisted telemetry, so it gets a startup baseline.
    assert freshness_monitor._last_seen_at["CONT002"] == restarted_at