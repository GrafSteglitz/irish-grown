-- One-time migration: add allergens column to products table
-- Run as a superuser or a role with DDL rights:
--   psql -U postgres -d irish_grown -f migrate_add_allergens.sql

BEGIN;

ALTER TABLE products
    ADD COLUMN IF NOT EXISTS allergens TEXT[] NOT NULL DEFAULT '{}';

COMMIT;
