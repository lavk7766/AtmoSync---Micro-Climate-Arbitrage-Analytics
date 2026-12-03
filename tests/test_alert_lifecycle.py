
import pytest

from simulator.alert_lifecycle import AlertLifecycleManager


def make_event(
    container_id="CONT001",
    timestamp="2026-12-02T10:00:00Z",
    temperature=2.0,
    humidity=92.0,
):
    return {
        "container_id": container_id,
        "timestamp": timestamp,
        "temperature_c": temperature,
        "humidity_pct": humidity,
    }


def make_alert(
    parameter="temperature_c",
    condition="ABOVE_MAXIMUM",
    observed_value=8.0,
):
    return {
        "parameter": parameter,
        "severity": "WARNING",
        "condition": condition,
        "observed_value": observed_value,
        "recommended_min": -1.0,
        "recommended_max": 4.0,
    }


def make_result(*alerts):
    return {
        "status": "WARNING" if alerts else "NORMAL",
        "alert_count": len(alerts),
        "alerts": list(alerts),
    }


def test_first_out_of_range_reading_creates_new_alert():
    manager = AlertLifecycleManager()

    transitions = manager.process_event(
        make_event(),
        make_result(make_alert()),
    )

    assert len(transitions) == 1
    assert transitions[0]["status"] == "NEW"
    assert transitions[0]["notification_required"] is True
    assert transitions[0]["observation_count"] == 1

    assert ("CONT001", "temperature_c") in manager.active_alerts


def test_repeated_out_of_range_reading_becomes_ongoing():
    manager = AlertLifecycleManager()

    manager.process_event(
        make_event(),
        make_result(make_alert()),
    )

    transitions = manager.process_event(
        make_event(timestamp="2026-12-02T10:00:05Z", temperature=9.0),
        make_result(make_alert(observed_value=9.0)),
    )

    assert len(transitions) == 1
    assert transitions[0]["status"] == "ONGOING"
    assert transitions[0]["notification_required"] is False
    assert transitions[0]["observation_count"] == 2
    assert transitions[0]["latest_value"] == 9.0

    # Repeated readings must not create additional history entries.
    assert len(manager.history) == 1


def test_return_to_range_marks_alert_as_recovered():
    manager = AlertLifecycleManager()

    manager.process_event(
        make_event(),
        make_result(make_alert()),
    )

    transitions = manager.process_event(
        make_event(
            timestamp="2026-12-02T10:00:10Z",
            temperature=2.0,
        ),
        make_result(),
    )

    assert len(transitions) == 1
    assert transitions[0]["status"] == "RECOVERED"
    assert transitions[0]["notification_required"] is True
    assert transitions[0]["recovery_value"] == 2.0

    assert ("CONT001", "temperature_c") not in manager.active_alerts
    assert len(manager.history) == 2


def test_temperature_can_recover_while_humidity_remains_active():
    manager = AlertLifecycleManager()

    manager.process_event(
        make_event(),
        make_result(
            make_alert("temperature_c", observed_value=8.0),
            make_alert(
                "humidity_pct",
                condition="BELOW_MINIMUM",
                observed_value=75.0,
            ),
        ),
    )

    transitions = manager.process_event(
        make_event(
            timestamp="2026-12-02T10:00:05Z",
            temperature=2.0,
            humidity=75.0,
        ),
        make_result(
            make_alert(
                "humidity_pct",
                condition="BELOW_MINIMUM",
                observed_value=75.0,
            ),
        ),
    )

    statuses = {
        transition["parameter"]: transition["status"]
        for transition in transitions
    }

    assert statuses == {
        "humidity_pct": "ONGOING",
        "temperature_c": "RECOVERED",
    }

    assert ("CONT001", "temperature_c") not in manager.active_alerts
    assert ("CONT001", "humidity_pct") in manager.active_alerts


def test_alerts_are_tracked_independently_per_container():
    manager = AlertLifecycleManager()

    manager.process_event(
        make_event("CONT001"),
        make_result(make_alert()),
    )

    transitions = manager.process_event(
        make_event(
            container_id="CONT002",
            timestamp="2026-12-02T10:00:05Z",
        ),
        make_result(),
    )

    assert transitions == []
    assert ("CONT001", "temperature_c") in manager.active_alerts


def test_new_alert_is_created_after_previous_alert_recovers():
    manager = AlertLifecycleManager()

    manager.process_event(
        make_event(),
        make_result(make_alert()),
    )

    manager.process_event(
        make_event(timestamp="2026-12-02T10:00:05Z"),
        make_result(),
    )

    transitions = manager.process_event(
        make_event(
            timestamp="2026-12-02T10:00:10Z",
            temperature=8.0,
        ),
        make_result(make_alert()),
    )

    assert transitions[0]["status"] == "NEW"
    assert transitions[0]["notification_required"] is True
    assert transitions[0]["observation_count"] == 1
    assert len(manager.history) == 3


def test_history_records_new_and_recovered_transitions_only():
    manager = AlertLifecycleManager()

    manager.process_event(
        make_event(),
        make_result(make_alert()),
    )

    manager.process_event(
        make_event(timestamp="2026-12-02T10:00:05Z"),
        make_result(make_alert(observed_value=9.0)),
    )

    manager.process_event(
        make_event(timestamp="2026-12-02T10:00:10Z"),
        make_result(),
    )

    assert [record["status"] for record in manager.history] == [
        "NEW",
        "RECOVERED",
    ]


def test_naive_timestamp_is_rejected():
    manager = AlertLifecycleManager()

    with pytest.raises(ValueError, match="timezone"):
        manager.process_event(
            make_event(timestamp="2026-12-02T10:00:00"),
            make_result(),
        )


def test_missing_container_id_is_rejected():
    manager = AlertLifecycleManager()

    with pytest.raises(ValueError, match="container_id"):
        manager.process_event(
            {"timestamp": "2026-12-02T10:00:00Z"},
            make_result(),
        )


def test_unsupported_alert_parameter_is_rejected():
    manager = AlertLifecycleManager()

    with pytest.raises(ValueError, match="Unsupported alert parameter"):
        manager.process_event(
            make_event(),
            make_result(make_alert(parameter="vibration_g")),
        )


def test_duplicate_parameter_in_one_result_is_rejected():
    manager = AlertLifecycleManager()

    with pytest.raises(ValueError, match="Duplicate alert parameter"):
        manager.process_event(
            make_event(),
            make_result(
                make_alert(),
                make_alert(observed_value=9.0),
            ),
        )
