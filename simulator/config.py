
# AtmoSync - IoT Simulator Configuration

# Simulator settings
NUM_CONTAINERS = 5
SIMULATION_INTERVAL_SECONDS = 5
# Simulation time acceleration.
# 1.0 = normal time
# 60.0 = 1 real second represents 1 simulated minute
# 3600.0 = 1 real second represents 1 simulated hour
SIMULATION_TIME_MULTIPLIER = 1.0
# Maximum total events generated per run.
# None means continuous simulation until CTRL+C.
MAX_EVENTS = None
# Illustrative transport speeds (km/h)
TRANSPORT_SPEED_KMH = {
    "road": 60.0,
    "rail": 80.0,
    "sea": 30.0,
}

# Sensor reading ranges (development assumptions)
TEMPERATURE_RANGE = (2.0, 10.0)
HUMIDITY_RANGE = (40.0, 90.0)
VIBRATION_RANGE = (0.0, 1.0)

# Temperature anomaly monitoring
# Prototype engineering defaults; not certified food-safety limits.

# Continuous time outside the product-specific temperature range
# before a sustained anomaly is emitted.
TEMPERATURE_ANOMALY_SUSTAINED_DURATION_SECONDS = 60.0

# Temperature must return this far inside the product range
# before the active temperature alert is recovered.
TEMPERATURE_ANOMALY_RECOVERY_HYSTERESIS_C = 0.5

# A larger interval between telemetry events breaks the
# continuity of a sustained-temperature observation.
TEMPERATURE_ANOMALY_MAX_TELEMETRY_GAP_SECONDS = 10.0

# Optional rate-of-change detection.
# Keep disabled until a suitable baseline is established.
TEMPERATURE_ANOMALY_MAX_RATE_OF_CHANGE_C_PER_SECOND = None
# Humidity anomaly monitoring
# Prototype engineering defaults; not certified storage or food-safety limits.

# Continuous time outside the product-specific humidity range
# before a sustained anomaly is emitted.
HUMIDITY_ANOMALY_SUSTAINED_DURATION_SECONDS = 60.0

# Humidity must return this far inside the product reference range
# before the active humidity alert is recovered.
# The monitor caps this margin at half the product's humidity range.
HUMIDITY_ANOMALY_RECOVERY_HYSTERESIS_PCT = 1.0
# Alert severity escalation
# Prototype operational escalation settings, not food-safety limits.

# Escalate an uninterrupted product-range breach to CRITICAL
# after this duration.
ALERT_CRITICAL_SUSTAINED_DURATION_SECONDS = 300.0


# Sensor freshness monitoring
# Timeouts are derived from the configured simulated sampling interval.

# Number of missed telemetry intervals before a WARNING.
SENSOR_STALE_WARNING_MISSED_INTERVALS = 3

# Number of missed telemetry intervals before a CRITICAL escalation.
SENSOR_STALE_CRITICAL_MISSED_INTERVALS = 12

SENSOR_STALE_WARNING_AFTER_SECONDS = (
    SIMULATION_INTERVAL_SECONDS * SENSOR_STALE_WARNING_MISSED_INTERVALS
)

SENSOR_STALE_CRITICAL_AFTER_SECONDS = (
    SIMULATION_INTERVAL_SECONDS * SENSOR_STALE_CRITICAL_MISSED_INTERVALS
)


# Event settings
SOURCE_TYPE = "synthetic_simulated"
# Scheduled temperature fault injection.
TEMPERATURE_FAULT_ENABLED = True
TEMPERATURE_FAULT_CONTAINER_ID = "CONT001"

# Values are measured in simulated seconds.
TEMPERATURE_FAULT_START_DELAY_SECONDS = 5.0
TEMPERATURE_FAULT_DURATION_SECONDS = 30.0

# Inject a high-temperature excursion above the product's
# recommended maximum, rather than hard-coding a product limit.
TEMPERATURE_FAULT_OFFSET_C = 5.0

# Optional scheduled humidity fault injection.
# Disabled by default to preserve ordinary simulator behavior.
HUMIDITY_FAULT_ENABLED = False
HUMIDITY_FAULT_CONTAINER_ID = "CONT001"
HUMIDITY_FAULT_START_DELAY_SECONDS = 10.0
HUMIDITY_FAULT_DURATION_SECONDS = 30.0
HUMIDITY_FAULT_VALUE_PCT = 75.0
