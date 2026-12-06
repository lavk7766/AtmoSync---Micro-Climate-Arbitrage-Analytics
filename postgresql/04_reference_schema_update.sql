-- AtmoSync PostgreSQL reference schema update
-- Date: 2026-12-06
-- Preserve original product reference notes

BEGIN;

ALTER TABLE raw.product_spoilage_reference
ADD COLUMN IF NOT EXISTS notes TEXT;

COMMIT;