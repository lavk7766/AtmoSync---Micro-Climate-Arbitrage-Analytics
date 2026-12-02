
import pytest

from simulator.alert_evaluator import evaluate_sensor_alerts
from simulator.product_reference import ProductReference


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


@pytest.fixture
def valid_event():
    return {
        "temperature_c": 2.0,
        "humidity_pct": 92.0,
    }


def test_normal_readings_produce_no_alerts(
    valid_event, product_reference
):
    result = evaluate_sensor_alerts(
        valid_event, product_reference
    )

    assert result["status"] == "NORMAL"
    assert result["alert_count"] == 0
    assert result["alerts"] == []


def test_boundary_readings_are_normal(
    product_reference,
):
    event = {
        "temperature_c": 4.0,
        "humidity_pct": 90.0,
    }

    result = evaluate_sensor_alerts(event, product_reference)

    assert result["status"] == "NORMAL"
    assert result["alert_count"] == 0


@pytest.mark.parametrize(
    ("temperature", "expected_condition"),
    [
        (5.0, "ABOVE_MAXIMUM"),
        (-2.0, "BELOW_MINIMUM"),
    ],
)
def test_temperature_out_of_range_produces_warning(
    product_reference,
    temperature,
    expected_condition,
):
    event = {
        "temperature_c": temperature,
        "humidity_pct": 92.0,
    }

    result = evaluate_sensor_alerts(event, product_reference)

    assert result["status"] == "WARNING"
    assert result["alert_count"] == 1
    assert result["alerts"][0]["parameter"] == "temperature_c"
    assert result["alerts"][0]["condition"] == expected_condition
    assert result["alerts"][0]["severity"] == "WARNING"


@pytest.mark.parametrize(
    ("humidity", "expected_condition"),
    [
        (98.0, "ABOVE_MAXIMUM"),
        (85.0, "BELOW_MINIMUM"),
    ],
)
def test_humidity_out_of_range_produces_warning(
    product_reference,
    humidity,
    expected_condition,
):
    event = {
        "temperature_c": 2.0,
        "humidity_pct": humidity,
    }

    result = evaluate_sensor_alerts(event, product_reference)

    assert result["status"] == "WARNING"
    assert result["alert_count"] == 1
    assert result["alerts"][0]["parameter"] == "humidity_pct"
    assert result["alerts"][0]["condition"] == expected_condition


def test_both_out_of_range_produce_two_alerts(
    product_reference,
):
    event = {
        "temperature_c": 5.0,
        "humidity_pct": 85.0,
    }

    result = evaluate_sensor_alerts(event, product_reference)

    assert result["status"] == "WARNING"
    assert result["alert_count"] == 2

    parameters = {
        alert["parameter"]
        for alert in result["alerts"]
    }

    assert parameters == {"temperature_c", "humidity_pct"}


@pytest.mark.parametrize(
    "invalid_value",
    [None, "cold", True, float("nan"), float("inf"), -float("inf")],
)
def test_invalid_temperature_reading_is_rejected(
    product_reference,
    invalid_value,
):
    event = {
        "temperature_c": invalid_value,
        "humidity_pct": 92.0,
    }

    with pytest.raises(ValueError, match="temperature_c"):
        evaluate_sensor_alerts(event, product_reference)


def test_missing_humidity_reading_is_rejected(
    product_reference,
):
    event = {"temperature_c": 2.0}

    with pytest.raises(ValueError, match="humidity_pct"):
        evaluate_sensor_alerts(event, product_reference)


def test_non_mapping_event_is_rejected(product_reference):
    with pytest.raises(TypeError, match="Event must be a mapping"):
        evaluate_sensor_alerts(None, product_reference)


def test_invalid_product_reference_is_rejected(valid_event):
    with pytest.raises(TypeError, match="ProductReference"):
        evaluate_sensor_alerts(valid_event, None)
