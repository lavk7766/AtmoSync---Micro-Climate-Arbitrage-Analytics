
from types import SimpleNamespace

import pytest
import simulator.sensor_simulator as simulator

@pytest.fixture(autouse=True)
def mock_alert_event_producer(monkeypatch):
    class FakeAlertEventProducer:
        def __init__(self):
            self.published_events = []
            self.closed = False

        def send_event(self, event):
            self.published_events.append(dict(event))

            return SimpleNamespace(
                topic="container_alert_events",
                partition=0,
                offset=len(self.published_events) - 1,
            )

        def close(self):
            self.closed = True

    monkeypatch.setattr(
        simulator,
        "AlertEventProducer",
        FakeAlertEventProducer,
    )
    monkeypatch.setattr(
        simulator,
        "load_active_alert_episodes",
        lambda: [],
    )

    monkeypatch.setattr(
        simulator,
        "load_last_valid_telemetry_timestamps",
        lambda: {},
    )
def test_simulator_stops_at_configured_event_limit(monkeypatch, capsys):
    published_events = []

    class FakeProducer:
        def send_event(self, event):
            published_events.append(event)
            return SimpleNamespace(
                topic="container_sensor_telemetry",
                partition=0,
                offset=len(published_events),
            )

        def close(self):
            pass

    monkeypatch.setattr(simulator, "MAX_EVENTS", 3)
    monkeypatch.setattr(
        simulator,
        "create_containers",
        lambda: ["CONT001", "CONT002"],
    )
    monkeypatch.setattr(simulator, "TelemetryProducer", FakeProducer)
    monkeypatch.setattr(
        simulator,
        "build_sensor_event",
        lambda container_id, product_reference=None, fault_injector=None: {
            "container_id": container_id
        },
    )
    monkeypatch.setattr(simulator, "event_to_dict", lambda event: event)
    monkeypatch.setattr(
        simulator,
        "validate_event",
        lambda event: (True, "Event is valid"),
    )
    monkeypatch.setattr(simulator.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(
    simulator,
    "load_product_references_for_containers",
    lambda containers: {},
)

    simulator.main()

    output = capsys.readouterr().out

    assert len(published_events) == 3
    assert "Total events generated: 3" in output
    assert "Total events published: 3" in output
    assert "Configured event limit reached." in output


def test_simulator_continuous_mode_stops_on_keyboard_interrupt(
    monkeypatch, capsys
):
    published_events = []
    build_calls = 0

    class FakeProducer:
        def send_event(self, event):
            published_events.append(event)
            return SimpleNamespace(
                topic="container_sensor_telemetry",
                partition=0,
                offset=len(published_events),
            )

        def close(self):
            pass

    def generate_event(
        container_id,
        product_reference=None,
        fault_injector=None,
    ):
        nonlocal build_calls
        build_calls += 1

        if build_calls > 1:
            raise KeyboardInterrupt

        return {"container_id": container_id}

    monkeypatch.setattr(simulator, "MAX_EVENTS", None)
    monkeypatch.setattr(
        simulator,
        "create_containers",
        lambda: ["CONT001"],
    )
    monkeypatch.setattr(simulator, "TelemetryProducer", FakeProducer)
    monkeypatch.setattr(simulator, "build_sensor_event", generate_event)
    monkeypatch.setattr(simulator, "event_to_dict", lambda event: event)
    monkeypatch.setattr(
        simulator,
        "validate_event",
        lambda event: (True, "Event is valid"),
    )
    monkeypatch.setattr(simulator.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(
    simulator,
    "load_product_references_for_containers",
    lambda containers: {},
)
    simulator.main()

    output = capsys.readouterr().out

    assert len(published_events) == 1
    assert "AtmoSync Simulator Stopped." in output
    assert "Total events generated: 1" in output
    assert "Total events published: 1" in output


def test_simulator_does_not_publish_invalid_events_and_closes_producer(
    monkeypatch, capsys
):
    published_events = []
    close_calls = []

    class FakeProducer:
        def send_event(self, event):
            published_events.append(event)

        def close(self):
            close_calls.append(True)

    monkeypatch.setattr(simulator, "MAX_EVENTS", 1)
    monkeypatch.setattr(
        simulator,
        "create_containers",
        lambda: ["CONT001"],
    )
    monkeypatch.setattr(simulator, "TelemetryProducer", FakeProducer)
    monkeypatch.setattr(
        simulator,
        "build_sensor_event",
        lambda container_id, product_reference=None, fault_injector=None: {
            "container_id": container_id
        },
    )
    monkeypatch.setattr(simulator, "event_to_dict", lambda event: event)
    monkeypatch.setattr(
        simulator,
        "validate_event",
        lambda event: (False, "Invalid test event"),
    )
    monkeypatch.setattr(
        simulator,
        "load_product_references_for_containers",
        lambda containers: {},
    )

    simulator.main()

    output = capsys.readouterr().out

    assert published_events == []
    assert close_calls == [True]
    assert "Invalid event: Invalid test event" in output
    assert "Total events generated: 1" in output
    assert "Total events published: 0" in output


def test_simulator_closes_producer_when_publishing_fails(monkeypatch):
    close_calls = []

    class FakeProducer:
        def send_event(self, event):
            raise RuntimeError("Kafka publishing failed")

        def close(self):
            close_calls.append(True)

    monkeypatch.setattr(simulator, "MAX_EVENTS", 1)
    monkeypatch.setattr(
        simulator,
        "create_containers",
        lambda: ["CONT001"],
    )
    monkeypatch.setattr(simulator, "TelemetryProducer", FakeProducer)
    monkeypatch.setattr(
        simulator,
        "build_sensor_event",
        lambda container_id, product_reference=None, fault_injector=None: {
            "container_id": container_id
        },
    )
    monkeypatch.setattr(simulator, "event_to_dict", lambda event: event)
    monkeypatch.setattr(
        simulator,
        "validate_event",
        lambda event: (True, "Event is valid"),
    )
    monkeypatch.setattr(
        simulator,
        "load_product_references_for_containers",
        lambda containers: {},
    )

    with pytest.raises(RuntimeError, match="Kafka publishing failed"):
        simulator.main()


    assert close_calls == [True]


def test_simulator_passes_correct_product_reference(monkeypatch):
    anomaly_calls = []

    class FakeAlertLifecycleManager:
        def restore_active_alerts(self, episodes):
            return 0

        def process_event(self, event, alert_result):
            return []

    class FakeTemperatureAnomalyMonitor:
        def __init__(self, **kwargs):
            pass

        def restore_active_breaches(
            self,
            episodes,
            product_references,
            restored_at,
        ):
            return 0

        def process_event(self, event, product_reference):
            anomaly_calls.append(
                (event["container_id"], product_reference)
            )
            return []

        def get_active_temperature_alert(self, container_id):
            return None

    class FakeHumidityAnomalyMonitor:
        def __init__(self, **kwargs):
            pass

        def restore_active_breaches(
            self,
            episodes,
            product_references,
            restored_at,
        ):
            return 0

        def process_event(self, event, product_reference):
            return []

        def get_active_humidity_alert(self, container_id):
            return None

    monkeypatch.setattr(
        simulator,
        "AlertLifecycleManager",
        FakeAlertLifecycleManager,
    )
    monkeypatch.setattr(
        simulator,
        "TemperatureAnomalyMonitor",
        FakeTemperatureAnomalyMonitor,
    )
    monkeypatch.setattr(
        simulator,
        "HumidityAnomalyMonitor",
        FakeHumidityAnomalyMonitor,
    )

    apple_reference = object()
    banana_reference = object()

    loader_calls = []
    event_calls = []

    class FakeProducer:
        def send_event(self, event):
            return SimpleNamespace(
                topic="container_sensor_telemetry",
                partition=0,
                offset=1,
            )

        def close(self):
            pass

    def fake_loader(containers):
        loader_calls.append(list(containers))
        return {
            "CONT001": apple_reference,
            "CONT002": banana_reference,
        }

    def fake_build_event(
        container_id,
        product_reference=None,
        fault_injector=None,
    ):
        event_calls.append((container_id, product_reference))

        return {
            "container_id": container_id,
        }

    monkeypatch.setattr(
        simulator,
        "TEMPERATURE_FAULT_ENABLED",
        False,
    )
    monkeypatch.setattr(simulator, "MAX_EVENTS", 2)
    monkeypatch.setattr(
        simulator,
        "create_containers",
        lambda: ["CONT001", "CONT002"],
    )
    monkeypatch.setattr(
        simulator,
        "load_product_references_for_containers",
        fake_loader,
    )
    monkeypatch.setattr(
        simulator,
        "TelemetryProducer",
        FakeProducer,
    )
    monkeypatch.setattr(
        simulator,
        "build_sensor_event",
        fake_build_event,
    )
    monkeypatch.setattr(
        simulator,
        "event_to_dict",
        lambda event: event,
    )
    monkeypatch.setattr(
        simulator,
        "validate_event",
        lambda event: (True, "Event is valid"),
    )
    monkeypatch.setattr(
        simulator,
        "evaluate_sensor_alerts",
        lambda event, product_reference: {
            "status": "NORMAL",
            "alert_count": 0,
            "alerts": [],
        },
    )

    simulator.main()

    assert loader_calls == [["CONT001", "CONT002"]]

    assert event_calls == [
        ("CONT001", apple_reference),
        ("CONT002", banana_reference),
    ]

    assert anomaly_calls == [
        ("CONT001", apple_reference),
        ("CONT002", banana_reference),
    ]
def test_metadata_failure_prevents_kafka_connection(monkeypatch):
    producer_attempts = []

    class FakeProducer:
        def __init__(self):
            producer_attempts.append(True)

    def failing_loader(containers):
        raise FileNotFoundError("Metadata configuration incomplete")

    monkeypatch.setattr(
        simulator,
        "create_containers",
        lambda: ["CONT001"],
    )
    monkeypatch.setattr(
        simulator,
        "load_product_references_for_containers",
        failing_loader,
    )
    monkeypatch.setattr(simulator, "TelemetryProducer", FakeProducer)

    with pytest.raises(
        FileNotFoundError,
        match="Metadata configuration incomplete",
    ):
        simulator.main()

    assert producer_attempts == []

def test_main_emits_sustained_temperature_anomaly_and_preserves_telemetry_schema(
    monkeypatch, capsys
):
    from datetime import datetime, timedelta, timezone

    from simulator.product_reference import ProductReference

    published_events = []
    event_number = 0

    reference = ProductReference(
        product_name="Apple",
        product_stage_or_variety="Fresh",
        recommended_temp_min_c=-1.0,
        recommended_temp_max_c=4.0,
        best_temp_c=2.0,
        humidity_min_pct=90.0,
        humidity_max_pct=95.0,
        shelf_life_min_hours=120.0,
        shelf_life_max_hours=240.0,
        data_source="Integration test",
    )

    base_time = datetime(2026, 12, 4, 10, 0, tzinfo=timezone.utc)

    class FakeProducer:
        def send_event(self, event):
            published_events.append(dict(event))
            return SimpleNamespace(
                topic="container_sensor_telemetry",
                partition=0,
                offset=len(published_events) - 1,
            )

        def close(self):
            pass

    def generate_event(
        container_id,
        product_reference=None,
        fault_injector=None,
    ):
        nonlocal event_number
        event_number += 1

        timestamp = base_time + timedelta(
            seconds=(event_number - 1) * 5
        )

        return {
            "event_id": f"TEST-{event_number:03d}",
            "container_id": container_id,
            "timestamp": timestamp.isoformat().replace("+00:00", "Z"),
            "temperature_c": 8.0,
            "humidity_pct": 92.0,
            "vibration_g": 0.1,
            "latitude": 28.6139,
            "longitude": 77.2090,
            "source_type": "synthetic_simulated",
        }

    monkeypatch.setattr(simulator, "MAX_EVENTS", 13)
    monkeypatch.setattr(
        simulator, "create_containers", lambda: ["CONT001"]
    )
    monkeypatch.setattr(
        simulator,
        "load_product_references_for_containers",
        lambda containers: {"CONT001": reference},
    )
    monkeypatch.setattr(
        simulator, "TEMPERATURE_FAULT_ENABLED", False
    )
    monkeypatch.setattr(
        simulator, "HUMIDITY_FAULT_ENABLED", False
    )
    monkeypatch.setattr(
        simulator.simulation_clock, "now", lambda: base_time
    )
    monkeypatch.setattr(simulator, "TelemetryProducer", FakeProducer)
    monkeypatch.setattr(simulator, "build_sensor_event", generate_event)
    monkeypatch.setattr(simulator, "event_to_dict", lambda event: event)
    monkeypatch.setattr(
        simulator, "validate_event", lambda event: (True, "Valid")
    )
    monkeypatch.setattr(
        simulator.time, "sleep", lambda seconds: None
    )

    simulator.main()

    output = capsys.readouterr().out

    # Thirteen readings span 60 seconds at five-second intervals.
    assert len(published_events) == 13

    # The sustained anomaly must be emitted through simulator.main().
    assert "TEMP_HIGH_SUSTAINED" in output
    assert '"status": "SUSTAINED"' in output

    # Only one initial temperature notification should be generated.
    assert output.count(
        "NEW ALERT [CONT001] temperature_c"
    ) == 1

    # The anomaly monitor must not add fields to Kafka telemetry.
    expected_fields = {
        "event_id",
        "container_id",
        "timestamp",
        "temperature_c",
        "humidity_pct",
        "vibration_g",
        "latitude",
        "longitude",
        "source_type",
    }

    for event in published_events:
        assert set(event) == expected_fields
        assert "anomaly_type" not in event

def test_main_keeps_temperature_alert_active_until_hysteresis_recovery(
    monkeypatch, capsys
):
    from datetime import datetime, timedelta, timezone

    from simulator.product_reference import ProductReference

    published_events = []
    readings = [5.0, 3.8, 3.5]
    event_number = 0
    base_time = datetime(2026, 12, 4, 10, 0, tzinfo=timezone.utc)

    reference = ProductReference(
        product_name="Apple",
        product_stage_or_variety="Fresh",
        recommended_temp_min_c=-1.0,
        recommended_temp_max_c=4.0,
        best_temp_c=2.0,
        humidity_min_pct=90.0,
        humidity_max_pct=95.0,
        shelf_life_min_hours=120.0,
        shelf_life_max_hours=240.0,
        data_source="Integration test",
    )

    class FakeProducer:
        def send_event(self, event):
            published_events.append(dict(event))
            return SimpleNamespace(
                topic="container_sensor_telemetry",
                partition=0,
                offset=len(published_events) - 1,
            )

        def close(self):
            pass

    def generate_event(
        container_id,
        product_reference=None,
        fault_injector=None,
    ):
        nonlocal event_number

        timestamp = base_time + timedelta(seconds=event_number * 5)

        event = {
            "event_id": f"RECOVERY-{event_number:03d}",
            "container_id": container_id,
            "timestamp": timestamp.isoformat().replace("+00:00", "Z"),
            "temperature_c": readings[event_number],
            "humidity_pct": 92.0,
            "vibration_g": 0.1,
            "latitude": 28.6139,
            "longitude": 77.2090,
            "source_type": "synthetic_simulated",
        }

        event_number += 1
        return event

    monkeypatch.setattr(simulator, "MAX_EVENTS", 3)
    monkeypatch.setattr(
        simulator, "create_containers", lambda: ["CONT001"]
    )
    monkeypatch.setattr(
        simulator,
        "load_product_references_for_containers",
        lambda containers: {"CONT001": reference},
    )
    monkeypatch.setattr(
        simulator, "TEMPERATURE_FAULT_ENABLED", False
    )
    monkeypatch.setattr(
        simulator, "HUMIDITY_FAULT_ENABLED", False
    )
    monkeypatch.setattr(
        simulator.simulation_clock, "now", lambda: base_time
    )
    monkeypatch.setattr(simulator, "TelemetryProducer", FakeProducer)
    monkeypatch.setattr(simulator, "build_sensor_event", generate_event)
    monkeypatch.setattr(simulator, "event_to_dict", lambda event: event)
    monkeypatch.setattr(
        simulator, "validate_event", lambda event: (True, "Valid")
    )
    monkeypatch.setattr(
        simulator.time, "sleep", lambda seconds: None
    )

    simulator.main()

    output = capsys.readouterr().out

    assert len(published_events) == 3

    # The initial breach generates exactly one NEW notification.
    assert output.count(
        "NEW ALERT [CONT001] temperature_c"
    ) == 1

    # Returning to 3.8 C must not recover the alert prematurely.
    assert output.count(
        "ALERT RECOVERED [CONT001] temperature_c"
    ) == 1

    # Recovery happens only at the configured 3.5 C margin.
    assert "reading returned to 3.50" in output

    # This short excursion must not become a sustained anomaly.
    assert "TEMP_HIGH_SUSTAINED" not in output

def test_main_emits_sustained_humidity_anomaly_and_preserves_telemetry_schema(
    monkeypatch, capsys
):
    from datetime import datetime, timedelta, timezone

    from simulator.product_reference import ProductReference

    published_events = []
    event_number = 0

    reference = ProductReference(
        product_name="Apple",
        product_stage_or_variety="Fresh",
        recommended_temp_min_c=-1.0,
        recommended_temp_max_c=4.0,
        best_temp_c=2.0,
        humidity_min_pct=90.0,
        humidity_max_pct=95.0,
        shelf_life_min_hours=120.0,
        shelf_life_max_hours=240.0,
        data_source="Integration test",
    )

    base_time = datetime(
        2026, 12, 5, 10, 0, tzinfo=timezone.utc
    )

    class FakeProducer:
        def send_event(self, event):
            published_events.append(dict(event))
            return SimpleNamespace(
                topic="container_sensor_telemetry",
                partition=0,
                offset=len(published_events) - 1,
            )

        def close(self):
            pass

    def generate_event(
        container_id,
        product_reference=None,
        fault_injector=None,
        humidity_fault_injector=None,
    ):
        nonlocal event_number

        timestamp = base_time + timedelta(
            seconds=event_number * 5
        )

        event = {
            "event_id": f"HUMIDITY-{event_number:03d}",
            "container_id": container_id,
            "timestamp": timestamp.isoformat().replace("+00:00", "Z"),
            "temperature_c": 2.0,
            "humidity_pct": 97.0,
            "vibration_g": 0.1,
            "latitude": 28.6139,
            "longitude": 77.2090,
            "source_type": "synthetic_simulated",
        }

        event_number += 1
        return event

    monkeypatch.setattr(simulator, "MAX_EVENTS", 13)
    monkeypatch.setattr(
        simulator, "create_containers", lambda: ["CONT001"]
    )
    monkeypatch.setattr(
        simulator,
        "load_product_references_for_containers",
        lambda containers: {"CONT001": reference},
    )
    monkeypatch.setattr(
        simulator, "TEMPERATURE_FAULT_ENABLED", False
    )
    monkeypatch.setattr(
        simulator, "HUMIDITY_FAULT_ENABLED", False
    )
    monkeypatch.setattr(
        simulator.simulation_clock, "now", lambda: base_time
    )
    monkeypatch.setattr(simulator, "TelemetryProducer", FakeProducer)
    monkeypatch.setattr(simulator, "build_sensor_event", generate_event)
    monkeypatch.setattr(simulator, "event_to_dict", lambda event: event)
    monkeypatch.setattr(
        simulator, "validate_event", lambda event: (True, "Valid")
    )
    monkeypatch.setattr(
        simulator.time, "sleep", lambda seconds: None
    )

    simulator.main()

    output = capsys.readouterr().out

    # Thirteen readings span 60 simulated seconds.
    assert len(published_events) == 13

    # The simulator must emit a sustained humidity anomaly.
    assert "HUMIDITY_HIGH_SUSTAINED" in output
    assert '"status": "SUSTAINED"' in output

    # The initial humidity alert should be notified only once.
    assert output.count(
        "NEW ALERT [CONT001] humidity_pct"
    ) == 1

    # The original Kafka telemetry schema must remain unchanged.
    expected_fields = {
        "event_id",
        "container_id",
        "timestamp",
        "temperature_c",
        "humidity_pct",
        "vibration_g",
        "latitude",
        "longitude",
        "source_type",
    }

    for event in published_events:
        assert set(event) == expected_fields
        assert "anomaly_type" not in event

def test_simulator_publishes_new_sustained_critical_and_recovered_alerts(
    monkeypatch,
):
    from datetime import datetime, timedelta, timezone

    from simulator.product_reference import ProductReference

    base_time = datetime(
        2026, 12, 7, 10, 0, tzinfo=timezone.utc
    )

    published_telemetry = []
    alert_producer_instances = []
    event_number = 0

    reference = ProductReference(
        product_name="Apple",
        product_stage_or_variety="Fresh",
        recommended_temp_min_c=-1.0,
        recommended_temp_max_c=4.0,
        best_temp_c=2.0,
        humidity_min_pct=90.0,
        humidity_max_pct=95.0,
        shelf_life_min_hours=120.0,
        shelf_life_max_hours=240.0,
        data_source="Integration test",
    )

    class FakeTelemetryProducer:
        def send_event(self, event):
            published_telemetry.append(dict(event))

            return SimpleNamespace(
                topic="container_sensor_telemetry",
                partition=0,
                offset=len(published_telemetry) - 1,
            )

        def close(self):
            pass

    class CapturingAlertProducer:
        def __init__(self):
            self.published_events = []
            self.closed = False
            alert_producer_instances.append(self)

        def send_event(self, event):
            self.published_events.append(dict(event))

            return SimpleNamespace(
                topic="container_alert_events",
                partition=0,
                offset=len(self.published_events) - 1,
            )

        def close(self):
            self.closed = True

    def generate_event(container_id, **kwargs):
        nonlocal event_number

        timestamp = base_time + timedelta(
            seconds=event_number * 5
        )

        # Maintain the high-temperature breach for 61 readings,
        # then return to the product's recommended temperature range.
        temperature = 8.0 if event_number < 61 else 2.0

        event = {
            "event_id": f"ALERT-TEST-{event_number:03d}",
            "container_id": container_id,
            "timestamp": (
                timestamp.isoformat().replace("+00:00", "Z")
            ),
            "temperature_c": temperature,
            "humidity_pct": 92.0,
            "vibration_g": 0.1,
            "latitude": 28.6139,
            "longitude": 77.2090,
            "source_type": "synthetic_simulated",
        }

        event_number += 1
        return event

    monkeypatch.setattr(simulator, "MAX_EVENTS", 62)

    monkeypatch.setattr(
        simulator,
        "create_containers",
        lambda: ["CONT001"],
    )

    monkeypatch.setattr(
        simulator,
        "load_product_references_for_containers",
        lambda containers: {"CONT001": reference},
    )

    monkeypatch.setattr(
        simulator,
        "TEMPERATURE_FAULT_ENABLED",
        False,
    )

    monkeypatch.setattr(
        simulator,
        "HUMIDITY_FAULT_ENABLED",
        False,
    )

    monkeypatch.setattr(
        simulator.simulation_clock,
        "now",
        lambda: base_time,
    )

    monkeypatch.setattr(
        simulator,
        "TelemetryProducer",
        FakeTelemetryProducer,
    )

    monkeypatch.setattr(
        simulator,
        "AlertEventProducer",
        CapturingAlertProducer,
    )

    monkeypatch.setattr(
        simulator,
        "build_sensor_event",
        generate_event,
    )

    monkeypatch.setattr(
        simulator,
        "event_to_dict",
        lambda event: event,
    )

    monkeypatch.setattr(
        simulator,
        "validate_event",
        lambda event: (True, "Valid test event"),
    )

    monkeypatch.setattr(
        simulator.time,
        "sleep",
        lambda seconds: None,
    )

    simulator.main()

    assert len(published_telemetry) == 62
    assert len(alert_producer_instances) == 1

    alert_producer = alert_producer_instances[0]
    alerts = alert_producer.published_events

    assert alert_producer.closed is True
    assert len(alerts) == 4

    assert [event["status"] for event in alerts] == [
        "NEW",
        "SUSTAINED",
        "ESCALATED",
        "RECOVERED",
    ]

    assert [event["severity"] for event in alerts] == [
        "WARNING",
        "WARNING",
        "CRITICAL",
        "CRITICAL",
    ]

    # All transitions belong to the same incident.
    episode_ids = {
        event["episode_id"]
        for event in alerts
    }

    assert len(episode_ids) == 1

    # Every transition has its own unique event ID.
    alert_event_ids = {
        event["alert_event_id"]
        for event in alerts
    }

    assert len(alert_event_ids) == 4

    assert all(
        event["event_payload"]["alert_event_id"]
        == event["alert_event_id"]
        for event in alerts
    )

    assert all(
        event["container_id"] == "CONT001"
        for event in alerts
    )
