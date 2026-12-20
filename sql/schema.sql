-- Olist data warehouse: star schema (DuckDB)
-- src/etl.py runs this file, so it is the only place where tables are defined.

-- Facts go first: DuckDB cannot replace a dimension that a fact still references.
DROP TABLE IF EXISTS fact_order_items;
DROP TABLE IF EXISTS fact_payments;
DROP TABLE IF EXISTS fact_reviews;

-- ========== Dimensions ==========

CREATE OR REPLACE TABLE dim_date (
    date_key     INTEGER PRIMARY KEY,   -- YYYYMMDD
    date         DATE    NOT NULL UNIQUE,
    year         INTEGER NOT NULL,
    quarter      INTEGER NOT NULL,
    month        INTEGER NOT NULL,
    month_name   VARCHAR NOT NULL,
    day          INTEGER NOT NULL,
    day_of_week  INTEGER NOT NULL       -- 1 = Monday ... 7 = Sunday
);

-- One row per customer_id (one per order). Count real people with customer_unique_id.
CREATE OR REPLACE TABLE dim_customers (
    customer_key        INTEGER PRIMARY KEY,
    customer_id         VARCHAR NOT NULL UNIQUE,
    customer_unique_id  VARCHAR NOT NULL,
    zip_prefix          VARCHAR NOT NULL,   -- text, to keep leading zeros
    city                VARCHAR NOT NULL,
    state               VARCHAR NOT NULL
);

CREATE OR REPLACE TABLE dim_products (
    product_key  INTEGER PRIMARY KEY,
    product_id   VARCHAR NOT NULL UNIQUE,
    category_pt  VARCHAR,                   -- NULL when missing in the source
    category_en  VARCHAR NOT NULL,          -- 'unknown' when missing or not translated
    weight_g     INTEGER,
    length_cm    INTEGER,
    height_cm    INTEGER,
    width_cm     INTEGER
);

CREATE OR REPLACE TABLE dim_sellers (
    seller_key  INTEGER PRIMARY KEY,
    seller_id   VARCHAR NOT NULL UNIQUE,
    zip_prefix  VARCHAR NOT NULL,
    city        VARCHAR NOT NULL,
    state       VARCHAR NOT NULL
);

-- ========== Facts ==========

-- Grain: one row per ordered item
CREATE OR REPLACE TABLE fact_order_items (
    order_id           VARCHAR NOT NULL,
    order_item_id      INTEGER NOT NULL,
    customer_key       INTEGER NOT NULL REFERENCES dim_customers (customer_key),
    product_key        INTEGER NOT NULL REFERENCES dim_products (product_key),
    seller_key         INTEGER NOT NULL REFERENCES dim_sellers (seller_key),
    purchase_date_key  INTEGER NOT NULL REFERENCES dim_date (date_key),
    order_status       VARCHAR NOT NULL,
    price              DECIMAL(12, 2) NOT NULL,
    freight_value      DECIMAL(12, 2) NOT NULL,
    delivery_days      INTEGER,             -- NULL when not delivered
    delay_days         INTEGER,             -- delivered minus estimated date (negative = early)
    is_late            INTEGER,             -- 1 / 0, NULL when not delivered
    review_score       DOUBLE,              -- average per order, NULL when no review
    PRIMARY KEY (order_id, order_item_id)
);

-- Grain: one row per payment
CREATE OR REPLACE TABLE fact_payments (
    order_id              VARCHAR NOT NULL,
    customer_key          INTEGER NOT NULL REFERENCES dim_customers (customer_key),
    purchase_date_key     INTEGER NOT NULL REFERENCES dim_date (date_key),
    order_status          VARCHAR NOT NULL,
    payment_sequential    INTEGER NOT NULL,
    payment_type          VARCHAR NOT NULL,
    payment_installments  INTEGER NOT NULL,
    payment_value         DECIMAL(12, 2) NOT NULL,
    PRIMARY KEY (order_id, payment_sequential)
);

-- Grain: one row per review. Used for text analysis; fact_order_items keeps the average score.
CREATE OR REPLACE TABLE fact_reviews (
    review_id        VARCHAR NOT NULL,
    order_id         VARCHAR NOT NULL,
    review_date_key  INTEGER NOT NULL REFERENCES dim_date (date_key),
    review_score     INTEGER NOT NULL,
    comment_title    VARCHAR,               -- as written by the customer, in Portuguese
    comment_message  VARCHAR,
    PRIMARY KEY (review_id, order_id)
);
