
import math
from collections.abc import Mapping

from simulator.product_reference import ProductReference


def _validate_reading(event, field_name):
    """Return a finite numeric sensor reading."""
    value = event.get(field_name)

    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
    ):
        raise ValueError(
            f"{field_name} must be a finite numeric value"
        )

    return float(value)


def evaluate_sensor_alerts(event, product_reference):
    """
    Evaluate temperature and humidity against product references.

    Returns NORMAL when both readings are within range.
    Returns WARNING with details for every out-of-range reading.

    This is a stateless evaluation. Alert lifecycle and recovery
    tracking will be handled separately.
    """
    if not isinstance(event, Mapping):
        raise TypeError("Event must be a mapping")

    if not isinstance(product_reference, ProductReference):
        raise TypeError(
            "product_reference must be a ProductReference"
        )

    temperature = _validate_reading(event, "temperature_c")
    humidity = _validate_reading(event, "humidity_pct")

    checks = (
        (
            "temperature_c",
            temperature,
            product_reference.recommended_temp_min_c,
            product_reference.recommended_temp_max_c,
        ),
        (
            "humidity_pct",
            humidity,
            product_reference.humidity_min_pct,
            product_reference.humidity_max_pct,
        ),
    )

    alerts = []

    for parameter, observed, minimum, maximum in checks:
        if observed < minimum:
            condition = "BELOW_MINIMUM"
        elif observed > maximum:
            condition = "ABOVE_MAXIMUM"
        else:
            continue

        alerts.append({
            "parameter": parameter,
            "severity": "WARNING",
            "condition": condition,
            "observed_value": observed,
            "recommended_min": minimum,
            "recommended_max": maximum,
        })

    return {
        "status": "WARNING" if alerts else "NORMAL",
        "alert_count": len(alerts),
        "alerts": alerts,
    }
