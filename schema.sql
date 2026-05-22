-- =============================================================================
-- Irish Grown – PostgreSQL schema
-- =============================================================================
-- Run against an empty database owned by a superuser (e.g. postgres):
--   psql -U postgres -d irish_grown -f schema.sql
--
-- After running, the application connects as the low-privilege role
-- "irishgrown_app" (created at the bottom of this file).
-- =============================================================================

BEGIN;

-- ---------------------------------------------------------------------------
-- Extensions
-- ---------------------------------------------------------------------------
CREATE EXTENSION IF NOT EXISTS "pgcrypto";   -- gen_random_uuid()
CREATE EXTENSION IF NOT EXISTS "citext";     -- case-insensitive text (emails)

-- ---------------------------------------------------------------------------
-- Enum types
-- ---------------------------------------------------------------------------
DO $$ BEGIN
    CREATE TYPE delivery_method_t AS ENUM (
        'collect_in_person',
        'market_pickup',
        'dropoff_box',
        'producer_delivery'
    );
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
    CREATE TYPE order_status_t AS ENUM (
        'pending',
        'confirmed',
        'shipped',
        'delivered',
        'cancelled',
        'refunded'
    );
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
    CREATE TYPE payment_method_t AS ENUM (
        'card',
        'cash_collection',
        'cash_delivery'
    );
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

-- =============================================================================
-- CUSTOMERS
-- =============================================================================
CREATE TABLE IF NOT EXISTS customers (
    id             UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    username       TEXT        NOT NULL,
    display_name   TEXT        NOT NULL,
    email          CITEXT      NOT NULL,
    password_hash  TEXT        NOT NULL,
    joined_at      TIMESTAMPTZ NOT NULL DEFAULT now(),

    CONSTRAINT customers_username_unique  UNIQUE (username),
    CONSTRAINT customers_email_unique     UNIQUE (email),
    CONSTRAINT customers_username_length  CHECK (char_length(username) BETWEEN 3 AND 50),
    CONSTRAINT customers_email_format     CHECK (email ~* '^[^@\s]+@[^@\s]+\.[^@\s]+$')
);

COMMENT ON TABLE  customers               IS 'Registered customer accounts.';
COMMENT ON COLUMN customers.password_hash IS 'Werkzeug scrypt hash — never store plaintext.';
COMMENT ON COLUMN customers.email         IS 'CITEXT so lookups are case-insensitive.';

-- =============================================================================
-- PRODUCERS
-- =============================================================================
CREATE TABLE IF NOT EXISTS producers (
    id             UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    username       TEXT        NOT NULL,
    business_name  TEXT        NOT NULL,
    address        TEXT,
    eircode        TEXT,
    county         TEXT,
    telephone      TEXT,
    description    TEXT,
    password_hash  TEXT        NOT NULL DEFAULT '',
    joined_at      TIMESTAMPTZ NOT NULL DEFAULT now(),

    CONSTRAINT producers_username_unique  UNIQUE (username),
    CONSTRAINT producers_username_length  CHECK (char_length(username) BETWEEN 3 AND 50),
    CONSTRAINT producers_eircode_format   CHECK (eircode IS NULL OR eircode ~ '^[A-Z0-9]{3}\s?[A-Z0-9]{4}$')
);

COMMENT ON TABLE producers IS 'Registered producer (seller) accounts.';

-- Producer categories (e.g. "Dairy & Eggs", "Baked Goods") — one row per tag
CREATE TABLE IF NOT EXISTS producer_categories (
    producer_id  UUID  NOT NULL REFERENCES producers(id) ON DELETE CASCADE,
    category     TEXT  NOT NULL,
    PRIMARY KEY (producer_id, category)
);

-- Per-producer settings (payment/delivery preferences, etc.)
CREATE TABLE IF NOT EXISTS producer_settings (
    producer_id      UUID           PRIMARY KEY REFERENCES producers(id) ON DELETE CASCADE,
    payment_methods  payment_method_t[]   NOT NULL DEFAULT '{}',
    delivery_methods delivery_method_t[]  NOT NULL DEFAULT '{}',
    updated_at       TIMESTAMPTZ    NOT NULL DEFAULT now()
);

-- Physical pickup / collection locations declared by a producer
CREATE TABLE IF NOT EXISTS pickup_locations (
    id           UUID  PRIMARY KEY DEFAULT gen_random_uuid(),
    producer_id  UUID  NOT NULL REFERENCES producers(id) ON DELETE CASCADE,
    name         TEXT  NOT NULL,
    address      TEXT,
    latitude     NUMERIC(9,6),
    longitude    NUMERIC(9,6),
    what3words   TEXT,
    location_type TEXT NOT NULL DEFAULT 'farm',

    CONSTRAINT pickup_locations_lat_range CHECK (latitude  IS NULL OR latitude  BETWEEN -90  AND  90),
    CONSTRAINT pickup_locations_lng_range CHECK (longitude IS NULL OR longitude BETWEEN -180 AND 180)
);

-- =============================================================================
-- MARKETS
-- =============================================================================
CREATE TABLE IF NOT EXISTS markets (
    id          TEXT        PRIMARY KEY,   -- stable slug, e.g. 'temple_bar'
    name        TEXT        NOT NULL,
    county      TEXT        NOT NULL,
    town        TEXT,
    address     TEXT,
    latitude    NUMERIC(9,6),
    longitude   NUMERIC(9,6),
    days        TEXT[]      NOT NULL DEFAULT '{}',
    open_time   TEXT,
    frequency   TEXT        NOT NULL DEFAULT 'weekly',
    description TEXT,

    CONSTRAINT markets_lat_range CHECK (latitude  IS NULL OR latitude  BETWEEN -90  AND  90),
    CONSTRAINT markets_lng_range CHECK (longitude IS NULL OR longitude BETWEEN -180 AND 180)
);

-- Which producers attend which markets
CREATE TABLE IF NOT EXISTS producer_markets (
    producer_id  UUID  NOT NULL REFERENCES producers(id) ON DELETE CASCADE,
    market_id    TEXT  NOT NULL REFERENCES markets(id)   ON DELETE CASCADE,
    PRIMARY KEY (producer_id, market_id)
);

-- =============================================================================
-- PRODUCTS
-- =============================================================================
CREATE TABLE IF NOT EXISTS products (
    id               UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    producer_id      UUID        NOT NULL REFERENCES producers(id) ON DELETE RESTRICT,
    name             TEXT        NOT NULL,
    description      TEXT,
    price            NUMERIC(8,2) NOT NULL,
    stock            INTEGER     NOT NULL DEFAULT 0,
    category         TEXT,
    image_path       TEXT,       -- relative path within /static/, e.g. "img/eggs.png"
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT now(),

    CONSTRAINT products_price_positive  CHECK (price  >= 0),
    CONSTRAINT products_stock_non_neg   CHECK (stock  >= 0)
);

COMMENT ON COLUMN products.image_path IS 'Path relative to /static/, e.g. img/eggs.png. Null = no image.';

-- Per-product delivery method overrides (falls back to producer_settings if absent)
CREATE TABLE IF NOT EXISTS product_delivery_methods (
    product_id       UUID               NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    delivery_method  delivery_method_t  NOT NULL,
    PRIMARY KEY (product_id, delivery_method)
);

-- Automatically update products.updated_at on any row change
CREATE OR REPLACE FUNCTION set_updated_at()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$;

CREATE OR REPLACE TRIGGER products_updated_at
    BEFORE UPDATE ON products
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

-- =============================================================================
-- COUPONS
-- =============================================================================
CREATE TABLE IF NOT EXISTS coupons (
    id             UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    producer_id    UUID        NOT NULL REFERENCES producers(id) ON DELETE CASCADE,
    code           TEXT        NOT NULL,
    discount_type  TEXT        NOT NULL DEFAULT 'percent', -- 'percent' | 'fixed'
    discount_value NUMERIC(8,2) NOT NULL,
    min_order      NUMERIC(8,2) NOT NULL DEFAULT 0,
    max_uses       INTEGER,
    uses_so_far    INTEGER     NOT NULL DEFAULT 0,
    expires_at     TIMESTAMPTZ,
    active         BOOLEAN     NOT NULL DEFAULT TRUE,
    auto_apply     BOOLEAN     NOT NULL DEFAULT FALSE,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),

    CONSTRAINT coupons_code_producer_unique UNIQUE (producer_id, code),
    CONSTRAINT coupons_discount_positive    CHECK (discount_value > 0),
    CONSTRAINT coupons_discount_type        CHECK (discount_type IN ('percent', 'fixed')),
    CONSTRAINT coupons_percent_max          CHECK (discount_type <> 'percent' OR discount_value <= 100)
);

-- =============================================================================
-- ORDERS
-- =============================================================================
CREATE TABLE IF NOT EXISTS orders (
    id               UUID             PRIMARY KEY DEFAULT gen_random_uuid(),
    customer_id      UUID             REFERENCES customers(id) ON DELETE SET NULL,
    -- Snapshot of contact details at time of order (customer may later change profile)
    delivery_first_name  TEXT         NOT NULL,
    delivery_last_name   TEXT         NOT NULL,
    delivery_email       TEXT         NOT NULL,
    delivery_phone       TEXT         NOT NULL,
    delivery_address     TEXT,
    delivery_town        TEXT,
    delivery_eircode     TEXT,
    delivery_method      delivery_method_t  NOT NULL,
    subtotal         NUMERIC(8,2)     NOT NULL,
    delivery_fee     NUMERIC(8,2)     NOT NULL DEFAULT 0,
    discount         NUMERIC(8,2)     NOT NULL DEFAULT 0,
    total            NUMERIC(8,2)     NOT NULL,
    coupon_code      TEXT,
    status           order_status_t   NOT NULL DEFAULT 'pending',
    placed_at        TIMESTAMPTZ      NOT NULL DEFAULT now(),
    updated_at       TIMESTAMPTZ      NOT NULL DEFAULT now(),

    CONSTRAINT orders_subtotal_non_neg  CHECK (subtotal     >= 0),
    CONSTRAINT orders_fee_non_neg       CHECK (delivery_fee >= 0),
    CONSTRAINT orders_discount_non_neg  CHECK (discount     >= 0),
    CONSTRAINT orders_total_non_neg     CHECK (total        >= 0)
);

COMMENT ON COLUMN orders.customer_id IS 'NULL for guest checkouts; SET NULL if account is later deleted.';
COMMENT ON COLUMN orders.delivery_email IS 'Snapshot — independent of customers.email.';

CREATE OR REPLACE TRIGGER orders_updated_at
    BEFORE UPDATE ON orders
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

-- Line items: one row per product per order
CREATE TABLE IF NOT EXISTS order_items (
    id            UUID         PRIMARY KEY DEFAULT gen_random_uuid(),
    order_id      UUID         NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    product_id    UUID         REFERENCES products(id) ON DELETE SET NULL,
    producer_id   UUID         REFERENCES producers(id) ON DELETE SET NULL,
    -- Snapshot of product data at time of order
    product_name  TEXT         NOT NULL,
    unit_price    NUMERIC(8,2) NOT NULL,
    quantity      INTEGER      NOT NULL,
    image_path    TEXT,

    CONSTRAINT order_items_qty_positive   CHECK (quantity   > 0),
    CONSTRAINT order_items_price_non_neg  CHECK (unit_price >= 0)
);

COMMENT ON COLUMN order_items.product_id IS 'Nullable — product may be deleted after order is placed.';

-- =============================================================================
-- INDEXES
-- =============================================================================

-- Customers
CREATE INDEX IF NOT EXISTS idx_customers_email    ON customers(email);
CREATE INDEX IF NOT EXISTS idx_customers_username ON customers(username);

-- Producers
CREATE INDEX IF NOT EXISTS idx_producers_username ON producers(username);
CREATE INDEX IF NOT EXISTS idx_producers_county   ON producers(county);

-- Products
CREATE INDEX IF NOT EXISTS idx_products_producer  ON products(producer_id);
CREATE INDEX IF NOT EXISTS idx_products_category  ON products(category);
CREATE INDEX IF NOT EXISTS idx_products_stock     ON products(stock) WHERE stock > 0;

-- Orders
CREATE INDEX IF NOT EXISTS idx_orders_customer    ON orders(customer_id);
CREATE INDEX IF NOT EXISTS idx_orders_placed_at   ON orders(placed_at DESC);
CREATE INDEX IF NOT EXISTS idx_orders_status      ON orders(status);

-- Order items
CREATE INDEX IF NOT EXISTS idx_order_items_order   ON order_items(order_id);
CREATE INDEX IF NOT EXISTS idx_order_items_product ON order_items(product_id);

-- Markets
CREATE INDEX IF NOT EXISTS idx_markets_county ON markets(county);

-- =============================================================================
-- APPLICATION USER (least-privilege)
-- =============================================================================
-- Run the block below as a superuser once per database.
-- The app connects as "irishgrown_app"; it has no DDL rights and cannot
-- access system tables.

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'irishgrown_app') THEN
        -- Replace <STRONG_PASSWORD> with a value from your secrets manager
        -- before running this script.
        CREATE ROLE irishgrown_app
            LOGIN
            PASSWORD '<STRONG_PASSWORD>'
            NOSUPERUSER
            NOCREATEDB
            NOCREATEROLE
            NOINHERIT
            CONNECTION LIMIT 20;
    END IF;
END;
$$;

-- Prevent the app role from creating objects in the public schema
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
REVOKE CREATE ON SCHEMA public FROM irishgrown_app;

-- Grant only the DML operations the app actually needs
GRANT USAGE ON SCHEMA public TO irishgrown_app;

GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE
    customers,
    producers,
    producer_categories,
    producer_settings,
    pickup_locations,
    markets,
    producer_markets,
    products,
    product_delivery_methods,
    coupons,
    orders,
    order_items
TO irishgrown_app;

-- Sequences: the app needs USAGE to call nextval/gen_random_uuid implicitly
GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO irishgrown_app;

-- Future tables created by a migration tool should auto-grant to the app role
ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO irishgrown_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT USAGE ON SEQUENCES TO irishgrown_app;

-- Add password_hash to existing producers table if it was created without it
ALTER TABLE producers ADD COLUMN IF NOT EXISTS password_hash TEXT NOT NULL DEFAULT '';

COMMIT;
