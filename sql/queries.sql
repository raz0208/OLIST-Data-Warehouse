-- Management queries on the Olist data warehouse.
-- Each "-- name:" line starts one query. src/app.py reads them from this file,
-- so the dashboard always shows the result of exactly this SQL.
--
-- Revenue = item prices, without freight, excluding canceled and unavailable orders.

-- ==================== 0. Overview ====================

-- name: overview
-- Headline numbers for items and orders
SELECT sum(price)                             AS revenue,
       count(DISTINCT order_id)               AS orders,
       count(*)                               AS items,
       sum(price) / count(DISTINCT order_id)  AS aov
FROM v_items;

-- ==================== 1. Sales ====================

-- name: sales_by_month
-- Monthly revenue trend and average order value (AOV)
SELECT month,
       sum(price)                             AS revenue,
       count(DISTINCT order_id)               AS orders,
       sum(price) / count(DISTINCT order_id)  AS aov
FROM v_items
GROUP BY month
ORDER BY month;

-- name: category_share
-- Share of revenue of each category
SELECT category,
       sum(price)                                   AS revenue,
       100.0 * sum(price) / sum(sum(price)) OVER () AS share_pct
FROM v_items
GROUP BY category
ORDER BY revenue DESC, category;

-- ==================== 2. Geography ====================

-- name: purchases_by_state
-- Top customer states by number of purchases
SELECT customer_state                                       AS state,
       count(DISTINCT order_id)                             AS orders,
       sum(price)                                           AS revenue,
       100.0 * count(DISTINCT order_id)
             / sum(count(DISTINCT order_id)) OVER ()        AS orders_pct
FROM v_items
GROUP BY customer_state
ORDER BY orders DESC, state;

-- name: in_out_state
-- Items bought from a seller in the customer's own state, or in another state.
-- Counted per item, because one order can have sellers in several states.
SELECT CASE WHEN customer_state = seller_state
            THEN 'In-state' ELSE 'Out-of-state' END  AS purchase_type,
       count(*)                                      AS items,
       100.0 * count(*) / sum(count(*)) OVER ()      AS items_pct,
       sum(price)                                    AS revenue,
       avg(freight_value)                            AS avg_freight
FROM v_items
GROUP BY purchase_type
ORDER BY purchase_type;

-- name: in_state_by_state
-- How much each state buys from its own sellers
SELECT customer_state                                            AS state,
       count(*)                                                  AS items,
       100.0 * avg((customer_state = seller_state)::INTEGER)     AS in_state_pct
FROM v_items
GROUP BY customer_state
ORDER BY in_state_pct DESC, state;

-- ==================== 3. Deliveries ====================

-- name: delivery_overview
-- Average delivery time and share of late orders
SELECT count(*)               AS delivered_orders,
       avg(delivery_days)     AS avg_days,
       100.0 * avg(is_late)   AS late_pct
FROM v_orders
WHERE delivery_days IS NOT NULL;

-- name: delivery_by_state
-- Average days from purchase to delivery, and share of late orders, by state
SELECT customer_state         AS state,
       count(*)               AS delivered_orders,
       avg(delivery_days)     AS avg_days,
       100.0 * avg(is_late)   AS late_pct
FROM v_orders
WHERE delivery_days IS NOT NULL
GROUP BY customer_state
ORDER BY avg_days DESC, state;

-- name: late_by_month
-- Share of late orders by month of purchase
SELECT month,
       count(*)               AS delivered_orders,
       100.0 * avg(is_late)   AS late_pct
FROM v_orders
WHERE delivery_days IS NOT NULL
GROUP BY month
ORDER BY month;

-- ==================== 4. Satisfaction ====================

-- name: rating_by_category
-- Average rating by category. DISTINCT: an order counts once per category,
-- even when it has several items of that category.
SELECT category,
       avg(review_score)  AS avg_rating,
       count(*)           AS rated_orders
FROM (SELECT DISTINCT order_id, category, review_score
      FROM v_items
      WHERE review_score IS NOT NULL)
GROUP BY category
ORDER BY avg_rating DESC, category;

-- name: rating_by_state
-- Average rating by customer state
SELECT customer_state     AS state,
       avg(review_score)  AS avg_rating,
       count(*)           AS rated_orders
FROM v_orders
WHERE review_score IS NOT NULL
GROUP BY customer_state
ORDER BY avg_rating DESC, state;

-- name: delay_correlation
-- Correlation with the rating: -1 = strong negative, 0 = none, +1 = strong positive
SELECT avg(review_score)                  AS avg_rating,
       corr(delay_days, review_score)     AS corr_delay,
       corr(delivery_days, review_score)  AS corr_delivery_time
FROM v_orders
WHERE delivery_days IS NOT NULL
  AND review_score IS NOT NULL;

-- name: rating_by_delay
-- Average rating by how early or late the order arrived
SELECT CASE WHEN delay_days < -7 THEN 'Over 7 days early'
            WHEN delay_days < 0  THEN '1 to 7 days early'
            WHEN delay_days = 0  THEN 'On the estimated day'
            WHEN delay_days <= 3 THEN '1 to 3 days late'
            WHEN delay_days <= 7 THEN '4 to 7 days late'
            ELSE 'Over 7 days late' END  AS arrival,
       avg(review_score)                 AS avg_rating,
       count(*)                          AS rated_orders
FROM v_orders
WHERE delay_days IS NOT NULL
  AND review_score IS NOT NULL
GROUP BY arrival
ORDER BY min(delay_days);

-- ==================== 5. Customers and payments ====================

-- name: repeat_rate
-- Returning customers = people who bought on two or more different days.
-- customer_unique_id identifies the person (customer_id is new for every order).
SELECT count(*)                                          AS customers,
       count(*) FILTER (WHERE days > 1)                  AS returning_customers,
       100.0 * count(*) FILTER (WHERE days > 1) / count(*)    AS repeat_rate_pct,
       100.0 * count(*) FILTER (WHERE orders > 1) / count(*)  AS incl_same_day_pct
FROM (SELECT customer_unique_id,
             count(*)                       AS orders,
             count(DISTINCT purchase_date)  AS days
      FROM v_orders
      GROUP BY customer_unique_id);

-- name: payment_methods
-- Distribution of payment methods
SELECT payment_type,
       count(*)                                      AS payments,
       100.0 * count(*) / sum(count(*)) OVER ()      AS payments_pct,
       sum(payment_value)                            AS value
FROM v_payments
GROUP BY payment_type
ORDER BY payments DESC, payment_type;

-- name: installments
-- Number of installments. Only credit cards offer them.
-- Two payments have 0 installments in the source: they are counted as 1.
SELECT greatest(payment_installments, 1)  AS installments,
       count(*)                           AS payments,
       avg(payment_value)                 AS avg_value
FROM v_payments
WHERE payment_type = 'credit_card'
GROUP BY 1
ORDER BY 1;
