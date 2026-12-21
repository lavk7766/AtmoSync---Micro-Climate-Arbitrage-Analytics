-- AtmoSync PostgreSQL RAW table definitions
-- Migration date: 2026-12-04
-- Nine RAW tables containing 76 columns

BEGIN;

-- 1. Container telemetry
CREATE TABLE IF NOT EXISTS raw.raw_container_telemetry (
    event_payload JSONB NOT NULL,
    kafka_topic TEXT NOT NULL,
    kafka_partition INTEGER NOT NULL,
    kafka_offset BIGINT NOT NULL,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_telemetry_kafka_position
        UNIQUE (kafka_topic, kafka_partition, kafka_offset)
);

-- 2. Container metadata
CREATE TABLE IF NOT EXISTS raw.raw_container_metadata (
    container_id TEXT,
    product_name TEXT,
    quantity DOUBLE PRECISION,
    quantity_unit TEXT,
    origin TEXT,
    destination TEXT,
    batch_id TEXT,
    source_type TEXT,
    ingested_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

-- 3. Market prices
CREATE TABLE IF NOT EXISTS raw.raw_market_prices (
    product_name TEXT,
    market_name TEXT,
    price DOUBLE PRECISION,
    currency TEXT,
    price_timestamp TIMESTAMPTZ,
    source_type TEXT,
    ingested_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

-- 4. Commodity prices
CREATE TABLE IF NOT EXISTS raw.raw_commodity_prices (
    commodity TEXT,
    market_name TEXT,
    market_lat DOUBLE PRECISION,
    market_lon DOUBLE PRECISION,
    price_per_kg DOUBLE PRECISION,
    price_date DATE
);

-- 5. Product spoilage reference
CREATE TABLE IF NOT EXISTS raw.product_spoilage_reference (
    product_name TEXT,
    product_stage_or_variety TEXT,
    recommended_temp_min_c DOUBLE PRECISION,
    recommended_temp_max_c DOUBLE PRECISION,
    best_temp_c DOUBLE PRECISION,
    humidity_min_pct DOUBLE PRECISION,
    humidity_max_pct DOUBLE PRECISION,
    shelf_life_min_hours DOUBLE PRECISION,
    shelf_life_max_hours DOUBLE PRECISION,
    data_source TEXT,
    source_url TEXT,
    loaded_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

-- 6. Monthly commodity prices
CREATE TABLE IF NOT EXISTS raw.raw_commodity_price_monthly (
    price_month DATE,
    commodity TEXT,
    unit TEXT,
    price DOUBLE PRECISION,
    source_file TEXT,
    loaded_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

-- 7. Historical sensor readings
CREATE TABLE IF NOT EXISTS raw.raw_sensor_readings (
    sensor_id TEXT,
    reading_ts TIMESTAMP,
    temperature_c DOUBLE PRECISION,
    humidity_pct DOUBLE PRECISION,
    loaded_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

-- 8. Route information
CREATE TABLE IF NOT EXISTS raw.raw_route_info (
    origin TEXT,
    destination TEXT,
    distance_km DOUBLE PRECISION,
    estimated_travel_hours DOUBLE PRECISION,
    transport_cost DOUBLE PRECISION,
    currency TEXT,
    source_type TEXT,
    ingested_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

-- 9. Household fridge readings
CREATE TABLE IF NOT EXISTS raw.raw_household_fridge_readings (
    fridge_number BIGINT,
    fridge_type TEXT,
    time_minutes DOUBLE PRECISION,
    t_amb DOUBLE PRECISION,
    t_ms DOUBLE PRECISION,
    t_ts DOUBLE PRECISION,
    t_vd DOUBLE PRECISION,
    t_ds DOUBLE PRECISION,
    t_fc DOUBLE PRECISION,
    rh_amb DOUBLE PRECISION,
    rh_ms DOUBLE PRECISION,
    rh_ts DOUBLE PRECISION,
    rh_vd DOUBLE PRECISION,
    rh_ds DOUBLE PRECISION,
    rh_fc DOUBLE PRECISION,
    tp DOUBLE PRECISION,
    source_file TEXT,
    loaded_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

-- Enable Row Level Security on all RAW tables

ALTER TABLE raw.raw_container_telemetry
ENABLE ROW LEVEL SECURITY;

ALTER TABLE raw.raw_container_metadata
ENABLE ROW LEVEL SECURITY;

ALTER TABLE raw.raw_market_prices
ENABLE ROW LEVEL SECURITY;

ALTER TABLE raw.raw_commodity_prices
ENABLE ROW LEVEL SECURITY;

ALTER TABLE raw.product_spoilage_reference
ENABLE ROW LEVEL SECURITY;

ALTER TABLE raw.raw_commodity_price_monthly
ENABLE ROW LEVEL SECURITY;

ALTER TABLE raw.raw_sensor_readings
ENABLE ROW LEVEL SECURITY;

ALTER TABLE raw.raw_route_info
ENABLE ROW LEVEL SECURITY;

ALTER TABLE raw.raw_household_fridge_readings
ENABLE ROW LEVEL SECURITY;

COMMIT;