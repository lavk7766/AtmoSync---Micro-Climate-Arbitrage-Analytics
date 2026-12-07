import json
import math
import time
from datetime import timedelta
from ingestion.active_alert_repository import (
    load_active_alert_episodes,
    load_last_valid_telemetry_timestamps,
)

from simulator import product_reference
from simulator.config import (
    SIMULATION_INTERVAL_SECONDS,
    SIMULATION_TIME_MULTIPLIER,
    MAX_EVENTS,
    TEMPERATURE_FAULT_ENABLED,
    TEMPERATURE_FAULT_CONTAINER_ID,
    TEMPERATURE_FAULT_START_DELAY_SECONDS,
    TEMPERATURE_FAULT_DURATION_SECONDS,
    TEMPERATURE_FAULT_OFFSET_C,
    HUMIDITY_FAULT_ENABLED,
    HUMIDITY_FAULT_CONTAINER_ID,
    HUMIDITY_FAULT_START_DELAY_SECONDS,
    HUMIDITY_FAULT_DURATION_SECONDS,
    HUMIDITY_FAULT_VALUE_PCT,
    TEMPERATURE_ANOMALY_SUSTAINED_DURATION_SECONDS,
    TEMPERATURE_ANOMALY_RECOVERY_HYSTERESIS_C,
    TEMPERATURE_ANOMALY_MAX_TELEMETRY_GAP_SECONDS,
    TEMPERATURE_ANOMALY_MAX_RATE_OF_CHANGE_C_PER_SECOND,
    HUMIDITY_ANOMALY_SUSTAINED_DURATION_SECONDS,
    HUMIDITY_ANOMALY_RECOVERY_HYSTERESIS_PCT,
    ALERT_CRITICAL_SUSTAINED_DURATION_SECONDS,
    SENSOR_STALE_WARNING_AFTER_SECONDS,
    SENSOR_STALE_CRITICAL_AFTER_SECONDS,
)

from simulator.event_builder import build_sensor_event, event_to_dict
from simulator.simulation_clock import simulation_clock
from simulator.temperature_fault_injector import (
    TemperatureFaultInjector,
    TemperatureFaultWindow,
)
from simulator.humidity_fault_injector import (
    HumidityFaultInjector,
    HumidityFaultWindow,
)
from simulator.product_reference import ProductReference
from simulator.container_generator import create_containers
from simulator.data_validator import validate_event
from simulator.alert_evaluator import evaluate_sensor_alerts
from simulator.alert_lifecycle import AlertLifecycleManager
from simulator.alert_event_manager import AlertEventManager
from kafka_client.alert_producer import AlertEventProducer
from simulator.temperature_anomaly import TemperatureAnomalyMonitor
from simulator.humidity_anomaly import HumidityAnomalyMonitor
from simulator.simulation_metadata import (
    load_product_references_for_containers,
)
from tests.test_temperature_anomaly import product_reference
from kafka_client.producer import TelemetryProducer
from simulator.sensor_freshness import SensorFreshnessMonitor


def create_temperature_fault_injector(
    containers,
    product_references,
    run_started_at,
):
    """
    Create a startup-relative fault schedule for one configured container.

    Fault injection requires a real ProductReference. If that reference
    is unavailable, return None rather than inventing product limits.
    """
    if not TEMPERATURE_FAULT_ENABLED:
        return None, None, "disabled in configuration"

    configured_id = TEMPERATURE_FAULT_CONTAINER_ID.strip().upper()

    target_container = next(
        (
            container_id
            for container_id in containers
            if str(container_id).strip().upper() == configured_id
        ),
        None,
    )

    if target_container is None:
        return (
            None,
            None,
            f"target container {configured_id} is not in this run",
        )

    product_reference = product_references.get(target_container)

    if product_reference is None:
        return (
            None,
            None,
            f"no product reference loaded for {target_container}",
        )

    if not isinstance(product_reference, ProductReference):
        raise TypeError(
            f"Invalid product reference for {target_container}"
        )

    settings = {
        "start delay": TEMPERATURE_FAULT_START_DELAY_SECONDS,
        "duration": TEMPERATURE_FAULT_DURATION_SECONDS,
        "temperature offset": TEMPERATURE_FAULT_OFFSET_C,
    }

    for setting_name, value in settings.items():
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
        ):
            raise ValueError(
                f"Temperature fault {setting_name} must be finite"
            )

    if TEMPERATURE_FAULT_START_DELAY_SECONDS < 0:
        raise ValueError(
            "Temperature fault start delay cannot be negative"
        )

    if TEMPERATURE_FAULT_DURATION_SECONDS <= 0:
        raise ValueError(
            "Temperature fault duration must be positive"
        )

    if TEMPERATURE_FAULT_OFFSET_C <= 0:
        raise ValueError(
            "Temperature fault offset must be positive"
        )

    recommended_max = product_reference.recommended_temp_max_c

    # Generate a high-temperature excursion relative to the
    # actual product reference assigned to this container.
    fault_temperature = float(
        recommended_max + TEMPERATURE_FAULT_OFFSET_C
    )

    fault_start = run_started_at + timedelta(
        seconds=TEMPERATURE_FAULT_START_DELAY_SECONDS
    )

    fault_end = fault_start + timedelta(
        seconds=TEMPERATURE_FAULT_DURATION_SECONDS
    )

    window = TemperatureFaultWindow(
        start_at=fault_start,
        end_at=fault_end,
        temperature_c=fault_temperature,
        label="simulated_high_temperature_excursion",
    )

    injector = TemperatureFaultInjector({
        target_container: [window]
    })

    details = {
        "container_id": target_container,
        "start_at": window.start_at,
        "end_at": window.end_at,
        "temperature_c": window.temperature_c,
        "recommended_max_c": recommended_max,
    }

    return injector, details, "active"


def create_humidity_fault_injector(
    containers,
    product_references,
    run_started_at,
):
    """Create an optional startup-relative humidity fault schedule."""
    if not HUMIDITY_FAULT_ENABLED:
        return None, None, "disabled in configuration"

    configured_id = HUMIDITY_FAULT_CONTAINER_ID.strip().upper()

    target_container = next(
        (
            container_id
            for container_id in containers
            if str(container_id).strip().upper() == configured_id
        ),
        None,
    )

    if target_container is None:
        return (
            None,
            None,
            f"target container {configured_id} is not in this run",
        )

    product_reference = product_references.get(target_container)

    if product_reference is None:
        return (
            None,
            None,
            f"no product reference loaded for {target_container}",
        )

    if not isinstance(product_reference, ProductReference):
        raise TypeError(
            f"Invalid product reference for {target_container}"
        )

    settings = {
        "start delay": HUMIDITY_FAULT_START_DELAY_SECONDS,
        "duration": HUMIDITY_FAULT_DURATION_SECONDS,
        "humidity value": HUMIDITY_FAULT_VALUE_PCT,
    }

    for setting_name, value in settings.items():
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
        ):
            raise ValueError(
                f"Humidity fault {setting_name} must be finite"
            )

    if HUMIDITY_FAULT_START_DELAY_SECONDS < 0:
        raise ValueError(
            "Humidity fault start delay cannot be negative"
        )

    if HUMIDITY_FAULT_DURATION_SECONDS <= 0:
        raise ValueError(
            "Humidity fault duration must be positive"
        )

    humidity_value = float(HUMIDITY_FAULT_VALUE_PCT)

    if not 0 <= humidity_value <= 100:
        raise ValueError(
            "Humidity fault value must be between 0 and 100"
        )

    minimum = product_reference.humidity_min_pct
    maximum = product_reference.humidity_max_pct

    if minimum <= humidity_value <= maximum:
        raise ValueError(
            "Configured humidity fault value is inside the product "
            "recommended humidity range"
        )

    fault_start = run_started_at + timedelta(
        seconds=HUMIDITY_FAULT_START_DELAY_SECONDS
    )

    fault_end = fault_start + timedelta(
        seconds=HUMIDITY_FAULT_DURATION_SECONDS
    )

    window = HumidityFaultWindow(
        start_at=fault_start,
        end_at=fault_end,
        humidity_pct=humidity_value,
        label="simulated_humidity_excursion",
    )

    injector = HumidityFaultInjector({
        target_container: [window]
    })

    details = {
        "container_id": target_container,
        "start_at": window.start_at,
        "end_at": window.end_at,
        "humidity_pct": window.humidity_pct,
        "recommended_min_pct": minimum,
        "recommended_max_pct": maximum,
    }

    return injector, details, "active"
def restore_persisted_alert_state(
    containers,
    product_references,
    alert_lifecycle,
    alert_event_manager,
    temperature_anomaly_monitor,
    humidity_anomaly_monitor,
    sensor_freshness_monitor,
    restored_at,
):
    """Restore persisted alert and telemetry state before simulation."""

    # Read the persisted snapshot.
    active_episodes = load_active_alert_episodes()
    last_seen_by_container = (
        load_last_valid_telemetry_timestamps()
    )

    # Restore event identity first, so later transitions reuse
    # the original episode IDs.
    restored_episode_count = (
        alert_event_manager.restore_active_episodes(
            active_episodes
        )
    )

    restored_lifecycle_count = (
        alert_lifecycle.restore_active_alerts(
            active_episodes
        )
    )

    restored_temperature_count = (
        temperature_anomaly_monitor.restore_active_breaches(
            active_episodes,
            product_references,
            restored_at,
        )
    )

    restored_humidity_count = (
        humidity_anomaly_monitor.restore_active_breaches(
            active_episodes,
            product_references,
            restored_at,
        )
    )

    # Restore persisted reading timestamps before registering containers.
    restored_telemetry_count = (
        sensor_freshness_monitor.restore_last_seen(
            last_seen_by_container
        )
    )

    # setdefault preserves restored timestamps for existing containers.
    sensor_freshness_monitor.register_containers(
        containers,
        restored_at,
    )

    restored_stale_count = (
        sensor_freshness_monitor.restore_active_stale_sensors(
            active_episodes
        )
    )

    return {
        "active_episodes": restored_episode_count,
        "lifecycle_alerts": restored_lifecycle_count,
        "temperature_breaches": restored_temperature_count,
        "humidity_breaches": restored_humidity_count,
        "telemetry_timestamps": restored_telemetry_count,
        "stale_sensor_alerts": restored_stale_count,
    }

def main():
    containers = create_containers()

    # Load product references once before connecting to Kafka.
    product_references = load_product_references_for_containers(
        containers
    )

    producer = None
    alert_producer = None

    events_generated = 0
    events_published = 0
    alert_events_published = 0

    # Maintain alert states throughout this simulator run.
    alert_lifecycle = AlertLifecycleManager()
    alert_event_manager = AlertEventManager()

    temperature_anomaly_monitor = TemperatureAnomalyMonitor(
        sustained_duration_seconds=(
            TEMPERATURE_ANOMALY_SUSTAINED_DURATION_SECONDS
        ),
        recovery_hysteresis_c=(
            TEMPERATURE_ANOMALY_RECOVERY_HYSTERESIS_C
        ),
        critical_duration_seconds=(
            ALERT_CRITICAL_SUSTAINED_DURATION_SECONDS
        ),
        max_telemetry_gap_seconds=(
            TEMPERATURE_ANOMALY_MAX_TELEMETRY_GAP_SECONDS
        ),
        max_rate_of_change_c_per_second=(
            TEMPERATURE_ANOMALY_MAX_RATE_OF_CHANGE_C_PER_SECOND
        ),
    )

    humidity_anomaly_monitor = HumidityAnomalyMonitor(
        sustained_duration_seconds=(
            HUMIDITY_ANOMALY_SUSTAINED_DURATION_SECONDS
        ),
        recovery_hysteresis_pct=(
            HUMIDITY_ANOMALY_RECOVERY_HYSTERESIS_PCT
        ),
        critical_duration_seconds=(
            ALERT_CRITICAL_SUSTAINED_DURATION_SECONDS
        ),
        max_telemetry_gap_seconds=(
            TEMPERATURE_ANOMALY_MAX_TELEMETRY_GAP_SECONDS
        ),
    )
    sensor_freshness_monitor = SensorFreshnessMonitor(
        warning_after_seconds=(
            SENSOR_STALE_WARNING_AFTER_SECONDS
        ),
        critical_after_seconds=(
            SENSOR_STALE_CRITICAL_AFTER_SECONDS
        ),
    )

    try:
        # Restore persisted state before starting new telemetry.
        run_started_at = simulation_clock.now()

        restoration_summary = restore_persisted_alert_state(
            containers=containers,
            product_references=product_references,
            alert_lifecycle=alert_lifecycle,
            alert_event_manager=alert_event_manager,
            temperature_anomaly_monitor=temperature_anomaly_monitor,
            humidity_anomaly_monitor=humidity_anomaly_monitor,
            sensor_freshness_monitor=sensor_freshness_monitor,
            restored_at=run_started_at,
        )

        print("\nPersisted state restored:")
        for name, count in restoration_summary.items():
            print(f"  {name}: {count}")

        # Initialize independent telemetry and alert Kafka producers.
        producer = TelemetryProducer()
        alert_producer = AlertEventProducer()

        # Start fault schedules after both producers are ready.
        fault_injector, fault_details, fault_status = (
            create_temperature_fault_injector(
                containers,
                product_references,
                run_started_at,
            )
        )

        (
            humidity_fault_injector,
            humidity_fault_details,
            humidity_fault_status,
        ) = create_humidity_fault_injector(
            containers,
            product_references,
            run_started_at,
        )

        print("AtmoSync IoT Simulator Started")
        print(f"Simulated containers: {len(containers)}")

        if MAX_EVENTS is None:
            print("Event limit: Unlimited")
        else:
            print(f"Event limit: {MAX_EVENTS}")

        if fault_details is not None:
            print("\nTemperature fault injection: ACTIVE")
            print(
                f"Target container: "
                f"{fault_details['container_id']}"
            )
            print(
                f"Fault window (simulated UTC): "
                f"{fault_details['start_at'].isoformat()} "
                f"to {fault_details['end_at'].isoformat()}"
            )
            print(
                f"Injected temperature: "
                f"{fault_details['temperature_c']:.2f} C"
            )
            print(
                f"Product recommended maximum: "
                f"{fault_details['recommended_max_c']:.2f} C\n"
            )
        else:
            print(
                "\nTemperature fault injection: INACTIVE "
                f"({fault_status})\n"
            )

        if humidity_fault_details is not None:
            print("\nHumidity fault injection: ACTIVE")
            print(
                f"Target container: "
                f"{humidity_fault_details['container_id']}"
            )
            print(
                f"Fault window (simulated UTC): "
                f"{humidity_fault_details['start_at'].isoformat()} "
                f"to {humidity_fault_details['end_at'].isoformat()}"
            )
            print(
                f"Injected humidity: "
                f"{humidity_fault_details['humidity_pct']:.2f}%"
            )
            print(
                f"Product recommended range: "
                f"{humidity_fault_details['recommended_min_pct']:.2f}% "
                f"to {humidity_fault_details['recommended_max_pct']:.2f}%\n"
            )
        else:
            print(
                "\nHumidity fault injection: INACTIVE "
                f"({humidity_fault_status})\n"
            )

        print("Sending telemetry to Kafka...")
        print("Press CTRL+C to stop.\n")

        while MAX_EVENTS is None or events_generated < MAX_EVENTS:
            for container_id in containers:
                if (
                    MAX_EVENTS is not None
                    and events_generated >= MAX_EVENTS
                ):
                    break

                event_kwargs = {
                    "product_reference": product_references.get(
                        container_id
                    ),
                    "fault_injector": fault_injector,
                }

                if humidity_fault_injector is not None:
                    event_kwargs["humidity_fault_injector"] = (
                        humidity_fault_injector
                    )

                event = build_sensor_event(
                    container_id,
                    **event_kwargs,
                )

                event_data = event_to_dict(event)
                events_generated += 1

                is_valid, message = validate_event(event_data)
                # Valid telemetry resets freshness.
                # Invalid telemetry must not reset the timer.
                freshness_events = []
                temperature_anomaly_events = []
                humidity_anomaly_events = []
                transitions = []

                if is_valid:
                    freshness_events.extend(
                        sensor_freshness_monitor.record_valid_event(
                            event_data,
                            observed_at=simulation_clock.now()
                        )
                    )

                # Check every registered container after each event.
                freshness_events.extend(
                    sensor_freshness_monitor.check_stale(
                        simulation_clock.now()
                    )
                )

                for freshness_event in freshness_events:
                    print(
                        "SENSOR FRESHNESS ALERT: "
                        + json.dumps(freshness_event, indent=4)
                    )
                if is_valid:
                    # Retrieve the reference assigned to this container.
                    product_reference = product_references.get(container_id)


                    if product_reference is not None:
                        # Detect sustained temperature anomalies.
                        temperature_anomaly_events = (
                            temperature_anomaly_monitor.process_event(
                                    event_data,
                                    product_reference,
                                )
                            )

                        # Detect sustained humidity anomalies.
                        humidity_anomaly_events = (
                            humidity_anomaly_monitor.process_event(
                                event_data,
                                product_reference,
                                )
                            )

                        # Evaluate immediate product-specific limits.
                        base_alert_result = evaluate_sensor_alerts(
                            event_data,
                            product_reference,
                        )

                        # Begin with immediate alerts from the evaluator.
                        effective_alerts_by_parameter = {
                            alert["parameter"]: alert
                            for alert in base_alert_result["alerts"]
                        }

                        # Stateful temperature monitoring controls
                        # the temperature alert and its recovery.
                        latched_temperature_alert = (
                            temperature_anomaly_monitor.get_active_temperature_alert(
                                container_id
                            )
                        )

                        if latched_temperature_alert is not None:
                            effective_alerts_by_parameter[
                                "temperature_c"
                            ] = latched_temperature_alert
                        else:
                            effective_alerts_by_parameter.pop(
                                "temperature_c",
                                None,
                            )

                        # Stateful humidity monitoring controls
                        # the humidity alert and its recovery.
                        latched_humidity_alert = (
                            humidity_anomaly_monitor.get_active_humidity_alert(
                                container_id
                            )
                        )

                        if latched_humidity_alert is not None:
                            effective_alerts_by_parameter[
                                "humidity_pct"
                            ] = latched_humidity_alert
                        else:
                            effective_alerts_by_parameter.pop(
                                "humidity_pct",
                                None,
                            )

                        effective_alerts = list(
                            effective_alerts_by_parameter.values()
                        )

                        alert_result = {
                            "status": (
                                "WARNING" if effective_alerts else "NORMAL"
                            ),
                            "alert_count": len(effective_alerts),
                            "alerts": effective_alerts,
                        }

                        # Update NEW / ONGOING / RECOVERED lifecycle.
                        transitions = alert_lifecycle.process_event(
                            event_data,
                            alert_result,
                        )

                        # Print newly detected temperature anomalies.
                        for anomaly in temperature_anomaly_events:
                            print(
                                "TEMPERATURE ANOMALY: "
                                + json.dumps(anomaly, indent=4)
                            )

                        # Print newly detected humidity anomalies.
                        for anomaly in humidity_anomaly_events:
                            print(
                                "HUMIDITY ANOMALY: "
                                + json.dumps(anomaly, indent=4)
                            )

                        # Print meaningful lifecycle transitions.
                        for transition in transitions:
                            if transition["status"] == "NEW":
                                print(
                                    f"NEW ALERT [{container_id}] "
                                    f"{transition['parameter']} "
                                    f"{transition['condition']}: "
                                    f"{transition['latest_value']:.2f} "
                                    f"(reference: "
                                    f"{transition['recommended_min']:.2f} "
                                    f"to "
                                    f"{transition['recommended_max']:.2f})"
                                )

                            elif transition["status"] == "RECOVERED":
                                    print(
                                        f"ALERT RECOVERED [{container_id}] "
                                        f"{transition['parameter']}: "
                                        f"reading returned to "
                                        f"{transition['recovery_value']:.2f}"
                                    )

                    metadata = producer.send_event(event_data)
                    events_published += 1

                    print(json.dumps(event_data, indent=4))
                    print(f"Validation: {message}")
                    print(f"Kafka Topic: {metadata.topic}")
                    print(f"Partition: {metadata.partition}")
                    print(f"Offset: {metadata.offset}\n")

                else:
                    # Invalid events are not evaluated or published.
                    print(f"Invalid event: {message}")
                # Convert all monitor and lifecycle transitions into
                # standardized persistent alert events.
                alert_events = alert_event_manager.process(
                    lifecycle_transitions=transitions,
                    temperature_events=temperature_anomaly_events,
                    humidity_events=humidity_anomaly_events,
                    freshness_events=freshness_events,
                    source_event=(
                        event_data if is_valid else None
                    ),
                )

                # Publish alert events independently from telemetry.
                for alert_event in alert_events:
                    alert_metadata = alert_producer.send_event(
                        alert_event
                    )

                    alert_events_published += 1

                    print(
                        "PERSISTENT ALERT EVENT PUBLISHED:"
                    )
                    print(
                        json.dumps(alert_event, indent=4)
                    )
                    print(
                        f"Kafka Topic: {alert_metadata.topic}"
                    )
                    print(
                        f"Partition: {alert_metadata.partition}"
                    )
                    print(
                        f"Offset: {alert_metadata.offset}\n"
                    )
            if (
                MAX_EVENTS is not None
                and events_generated >= MAX_EVENTS
            ):
                print("\nConfigured event limit reached.")
                break

            # Keep the configured idle interval consistent with simulated time.
        real_sleep_seconds = (
            SIMULATION_INTERVAL_SECONDS / SIMULATION_TIME_MULTIPLIER
            )

        time.sleep(real_sleep_seconds)

    except KeyboardInterrupt:
        print("\nAtmoSync Simulator Stopped.")

    finally:
        try:
            if alert_producer is not None:
                alert_producer.close()
        finally:
            if producer is not None:
                producer.close()

        print("Kafka producers closed.")
        print(f"Total events generated: {events_generated}")
        print(f"Total events published: {events_published}")
        print(f"Total alert events published: {alert_events_published}")


if __name__ == "__main__":
    main()
