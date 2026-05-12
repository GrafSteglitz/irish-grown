-- =============================================================================
-- Migration: add reviews table
-- =============================================================================
-- Run against the live database as a superuser (or a role with DDL rights):
--   psql -U postgres -d irish_grown -f migrate_add_reviews.sql
-- =============================================================================

BEGIN;

CREATE TABLE IF NOT EXISTS reviews (
    id           UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    product_id   UUID        NOT NULL REFERENCES products(id)  ON DELETE CASCADE,
    customer_id  UUID        NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
    rating       SMALLINT    NOT NULL,
    body         TEXT,
    is_anonymous BOOLEAN     NOT NULL DEFAULT FALSE,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),

    CONSTRAINT reviews_one_per_customer UNIQUE (product_id, customer_id),
    CONSTRAINT reviews_rating_range     CHECK  (rating BETWEEN 1 AND 5)
);

COMMENT ON TABLE  reviews              IS 'Customer product reviews — one per customer per product, purchase-gated.';
COMMENT ON COLUMN reviews.is_anonymous IS 'When true, display name is hidden from public view.';

CREATE INDEX IF NOT EXISTS idx_reviews_product  ON reviews(product_id);
CREATE INDEX IF NOT EXISTS idx_reviews_customer ON reviews(customer_id);

-- Grant the app role DML access
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE reviews TO irishgrown_app;

COMMIT;
