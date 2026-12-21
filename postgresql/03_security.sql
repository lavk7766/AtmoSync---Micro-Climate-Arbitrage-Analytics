-- AtmoSync PostgreSQL security configuration
-- Service account passwords must be configured separately.
-- Never store credentials in this file.

BEGIN;

-- 1. Create permission roles

DO $$
DECLARE
    role_name TEXT;
BEGIN
    FOREACH role_name IN ARRAY ARRAY[
        'atmosync_loader',
        'atmosync_dbt',
        'atmosync_reader'
    ]
    LOOP
        IF NOT EXISTS (
            SELECT 1 FROM pg_roles
            WHERE rolname = role_name
        ) THEN
            EXECUTE format(
                'CREATE ROLE %I NOLOGIN NOSUPERUSER
                 NOCREATEDB NOCREATEROLE
                 NOREPLICATION NOBYPASSRLS',
                role_name
            );
        END IF;
    END LOOP;
END $$;


-- 2. Create service accounts

DO $$
DECLARE
    role_name TEXT;
BEGIN
    FOREACH role_name IN ARRAY ARRAY[
        'atmosync_loader_svc',
        'atmosync_dbt_svc',
        'atmosync_reader_svc'
    ]
    LOOP
        IF NOT EXISTS (
            SELECT 1 FROM pg_roles
            WHERE rolname = role_name
        ) THEN
            EXECUTE format(
                'CREATE ROLE %I LOGIN INHERIT NOSUPERUSER
                 NOCREATEDB NOCREATEROLE
                 NOREPLICATION NOBYPASSRLS',
                role_name
            );
        END IF;
    END LOOP;
END $$;


-- 3. Assign role memberships

GRANT atmosync_loader TO atmosync_loader_svc;
GRANT atmosync_dbt TO atmosync_dbt_svc;
GRANT atmosync_reader TO atmosync_reader_svc;


-- 4. Database connection permissions

GRANT CONNECT ON DATABASE postgres
TO atmosync_loader, atmosync_dbt, atmosync_reader;


-- 5. Loader permissions

GRANT USAGE ON SCHEMA raw
TO atmosync_loader;

GRANT SELECT, INSERT
ON raw.raw_container_telemetry
TO atmosync_loader;


-- 6. dbt permissions

GRANT USAGE ON SCHEMA raw
TO atmosync_dbt;

GRANT SELECT ON ALL TABLES IN SCHEMA raw
TO atmosync_dbt;

GRANT USAGE, CREATE
ON SCHEMA staging, intermediate, marts
TO atmosync_dbt;


-- 7. Reader permissions

GRANT USAGE
ON SCHEMA staging, intermediate, marts
TO atmosync_reader;

-- SELECT access to approved analytical models
-- will be configured after model creation.


-- 8. Loader RLS policies

ALTER TABLE raw.raw_container_telemetry
ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS telemetry_loader_select
ON raw.raw_container_telemetry;

CREATE POLICY telemetry_loader_select
ON raw.raw_container_telemetry
FOR SELECT
TO atmosync_loader
USING (true);

DROP POLICY IF EXISTS telemetry_loader_insert
ON raw.raw_container_telemetry;

CREATE POLICY telemetry_loader_insert
ON raw.raw_container_telemetry
FOR INSERT
TO atmosync_loader
WITH CHECK (true);


-- 9. dbt RAW read policies

DO $$
DECLARE
    table_name TEXT;
BEGIN
    FOREACH table_name IN ARRAY ARRAY[
        'raw_container_telemetry',
        'raw_container_metadata',
        'raw_market_prices',
        'raw_commodity_prices',
        'raw_commodity_price_monthly',
        'raw_household_fridge_readings',
        'raw_route_info',
        'raw_sensor_readings',
        'product_spoilage_reference'
    ]
    LOOP
        EXECUTE format(
            'ALTER TABLE raw.%I ENABLE ROW LEVEL SECURITY',
            table_name
        );

        EXECUTE format(
            'DROP POLICY IF EXISTS dbt_read_raw ON raw.%I',
            table_name
        );

        EXECUTE format(
            'CREATE POLICY dbt_read_raw ON raw.%I
             FOR SELECT TO atmosync_dbt USING (true)',
            table_name
        );
    END LOOP;
END $$;

COMMIT;