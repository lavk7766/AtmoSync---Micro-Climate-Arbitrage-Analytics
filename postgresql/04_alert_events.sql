
-- AtmoSync persistent alert event storage
-- Target: Supabase PostgreSQL
-- Depends on:
--   postgresql/01_setup.sql
--   postgresql/02_raw_tables.sql
--   postgresql/03_security.sql
--
-- This migration creates append-only alert history.
-- It does not modify telemetry tables or existing migration files.

BEGIN;

-- 1. Create persistent alert event table

CREATE TABLE IF NOT EXISTS raw.raw_container_alert_events (
    alert_event_id TEXT NOT NULL,
    episode_id TEXT NOT NULL,
    source_event_id TEXT,

    container_id TEXT NOT NULL,
    parameter TEXT NOT NULL,
    alert_type TEXT NOT NULL,

    status TEXT NOT NULL,
    severity TEXT NOT NULL,
    condition TEXT,

    event_ts TIMESTAMPTZ NOT NULL,
    first_seen_at TIMESTAMPTZ,
    last_seen_at TIMESTAMPTZ,
    recovered_at TIMESTAMPTZ,

    observed_value DOUBLE PRECISION,
    recommended_min DOUBLE PRECISION,
    recommended_max DOUBLE PRECISION,

    notification_required BOOLEAN NOT NULL DEFAULT FALSE,

    recovery_reason TEXT,
    interruption_reason TEXT,

    simulator_run_id TEXT,

    event_payload JSONB NOT NULL,

    kafka_topic TEXT NOT NULL,
    kafka_partition INTEGER NOT NULL,
    kafka_offset BIGINT NOT NULL,

    ingested_at TIMESTAMPTZ NOT NULL
        DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT uq_alert_event_id
        UNIQUE (alert_event_id),

    CONSTRAINT uq_alert_kafka_position
        UNIQUE (
            kafka_topic,
            kafka_partition,
            kafka_offset
        ),

    CONSTRAINT ck_alert_status
        CHECK (
            status IN (
                'NEW',
                'ONGOING',
                'SUSTAINED',
                'ESCALATED',
                'INTERRUPTED',
                'RECOVERED',
                'OBSERVED',
                'ACKNOWLEDGED',
                'RESOLVED'
            )
        ),

    CONSTRAINT ck_alert_severity
        CHECK (
            severity IN (
                'INFO',
                'WARNING',
                'CRITICAL'
            )
        ),

    CONSTRAINT ck_alert_partition
        CHECK (kafka_partition >= 0),

    CONSTRAINT ck_alert_offset
        CHECK (kafka_offset >= 0),

    CONSTRAINT ck_alert_payload_object
        CHECK (jsonb_typeof(event_payload) = 'object'),

    CONSTRAINT ck_alert_reference_bounds
        CHECK (
            recommended_min IS NULL
            OR recommended_max IS NULL
            OR recommended_min <= recommended_max
        )
);

-- 2. Add indexes for alert analytics and incident lookup

CREATE INDEX IF NOT EXISTS idx_alert_episode_event_ts
ON raw.raw_container_alert_events (
    episode_id,
    event_ts,
    alert_event_id
);

CREATE INDEX IF NOT EXISTS idx_alert_container_event_ts
ON raw.raw_container_alert_events (
    container_id,
    event_ts DESC
);

CREATE INDEX IF NOT EXISTS idx_alert_status_severity
ON raw.raw_container_alert_events (
    status,
    severity,
    event_ts DESC
);

-- 3. Grant restricted loader permissions

GRANT USAGE ON SCHEMA raw
TO atmosync_loader;

GRANT SELECT, INSERT
ON raw.raw_container_alert_events
TO atmosync_loader;

-- 4. Grant dbt read access

GRANT USAGE ON SCHEMA raw
TO atmosync_dbt;

GRANT SELECT
ON raw.raw_container_alert_events
TO atmosync_dbt;

-- 5. Enable Row Level Security

ALTER TABLE raw.raw_container_alert_events
ENABLE ROW LEVEL SECURITY;

-- Loader read policy

DROP POLICY IF EXISTS alert_events_loader_select
ON raw.raw_container_alert_events;

CREATE POLICY alert_events_loader_select
ON raw.raw_container_alert_events
FOR SELECT
TO atmosync_loader
USING (true);

-- Loader insert policy

DROP POLICY IF EXISTS alert_events_loader_insert
ON raw.raw_container_alert_events;

CREATE POLICY alert_events_loader_insert
ON raw.raw_container_alert_events
FOR INSERT
TO atmosync_loader
WITH CHECK (true);

-- dbt read policy

DROP POLICY IF EXISTS alert_events_dbt_select
ON raw.raw_container_alert_events;

CREATE POLICY alert_events_dbt_select
ON raw.raw_container_alert_events
FOR SELECT
TO atmosync_dbt
USING (true);

COMMENT ON TABLE raw.raw_container_alert_events IS
'Append-only history of AtmoSync container alert lifecycle events';

COMMIT;
