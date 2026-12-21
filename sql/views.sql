-- Flat views on top of the star schema. They keep the queries in queries.sql short.
-- src/etl.py runs this file after loading the tables.
--
-- A "sale" is any order that was not canceled or unavailable. That rule is applied here, once.
-- Only v_all_orders keeps the other orders too.
--
-- The text-to-SQL assistant writes its queries on these views. When a column changes here,
-- update its description in src/schema_card.py.

-- One row per ordered item. The delivery and review values belong to the order and repeat on each
-- of its items: use them with SELECT DISTINCT order_id, or on v_orders.
CREATE OR REPLACE VIEW v_items AS
SELECT f.order_id,
       p.product_id,
       s.seller_id,
       c.customer_unique_id,
       d.year,
       date_trunc('month', d.date)::DATE AS month,
       d.date         AS purchase_date,
       c.state        AS customer_state,
       c.city         AS customer_city,
       s.state        AS seller_state,
       s.city         AS seller_city,
       p.category_en  AS category,
       f.price,
       f.freight_value,
       f.delivery_days,
       f.is_late,
       f.review_score
FROM fact_order_items f
JOIN dim_date d      ON d.date_key = f.purchase_date_key
JOIN dim_customers c USING (customer_key)
JOIN dim_products p  USING (product_key)
JOIN dim_sellers s   USING (seller_key)
WHERE f.order_status NOT IN ('canceled', 'unavailable');

-- One row per order: the place for averages of delivery and review values.
CREATE OR REPLACE VIEW v_orders AS
WITH orders AS (
    SELECT order_id, customer_key, purchase_date_key,
           delivery_days, delay_days, is_late, review_score,
           count(*) AS items, sum(price) AS order_value
    FROM fact_order_items
    WHERE order_status NOT IN ('canceled', 'unavailable')
    GROUP BY ALL
)
SELECT o.order_id,
       c.customer_unique_id,
       c.state  AS customer_state,
       c.city   AS customer_city,
       d.year,
       d.date   AS purchase_date,
       date_trunc('month', d.date)::DATE AS month,
       o.items,
       o.order_value,
       o.delivery_days,
       o.delay_days,
       o.is_late,
       o.review_score
FROM orders o
JOIN dim_date d      ON d.date_key = o.purchase_date_key
JOIN dim_customers c USING (customer_key);

-- One row per payment
CREATE OR REPLACE VIEW v_payments AS
SELECT f.order_id,
       d.year,
       date_trunc('month', d.date)::DATE AS month,
       c.state AS customer_state,
       f.payment_type,
       f.payment_installments,
       f.payment_value
FROM fact_payments f
JOIN dim_date d      ON d.date_key = f.purchase_date_key
JOIN dim_customers c USING (customer_key)
WHERE f.order_status NOT IN ('canceled', 'unavailable');

-- One row per review, with the delivery outcome of its order
CREATE OR REPLACE VIEW v_reviews AS
SELECT r.review_id,
       o.order_id,
       o.year,
       o.month,
       o.customer_state,
       r.review_score,
       r.comment_title,
       r.comment_message,
       CASE WHEN o.is_late = 1 THEN 'late'
            WHEN o.is_late = 0 THEN 'on time'
            ELSE 'not delivered' END AS delivery
FROM fact_reviews r
JOIN v_orders o USING (order_id);

-- One row per order, whatever its status. The only view with canceled and unavailable orders:
-- some of them have no items, and exist only among the payments.
CREATE OR REPLACE VIEW v_all_orders AS
WITH orders AS (
    SELECT order_id, customer_key, purchase_date_key, order_status FROM fact_order_items
    UNION
    SELECT order_id, customer_key, purchase_date_key, order_status FROM fact_payments
)
SELECT o.order_id,
       o.order_status,
       c.customer_unique_id,
       c.state  AS customer_state,
       d.year,
       date_trunc('month', d.date)::DATE AS month,
       d.date   AS purchase_date
FROM orders o
JOIN dim_date d      ON d.date_key = o.purchase_date_key
JOIN dim_customers c USING (customer_key);
