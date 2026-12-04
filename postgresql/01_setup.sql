-- AtmoSync PostgreSQL database setup
-- Cloud provider: Supabase
-- PostgreSQL version tested: 17.12
-- Migration date: 2026-12-04

BEGIN;

CREATE SCHEMA IF NOT EXISTS raw;
CREATE SCHEMA IF NOT EXISTS staging;
CREATE SCHEMA IF NOT EXISTS intermediate;
CREATE SCHEMA IF NOT EXISTS marts;

COMMIT;