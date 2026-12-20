"""Data-quality checks on the raw Olist CSVs. No UI code: every function returns a DataFrame.

Print a text summary with: python src/eda.py
"""
from pathlib import Path

import duckdb
import pandas as pd

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

FILES = {
    "orders": "olist_orders_dataset.csv",
    "customers": "olist_customers_dataset.csv",
    "order_items": "olist_order_items_dataset.csv",
    "order_payments": "olist_order_payments_dataset.csv",
    "order_reviews": "olist_order_reviews_dataset.csv",
    "products": "olist_products_dataset.csv",
    "sellers": "olist_sellers_dataset.csv",
    "geolocation": "olist_geolocation_dataset.csv",
    "translation": "product_category_name_translation.csv",
}

# Columns that are not text. Everything else stays text, so zip codes keep their leading zeros.
TYPES = {
    "orders": {
        "order_purchase_timestamp": "TIMESTAMP",
        "order_approved_at": "TIMESTAMP",
        "order_delivered_carrier_date": "TIMESTAMP",
        "order_delivered_customer_date": "TIMESTAMP",
        "order_estimated_delivery_date": "TIMESTAMP",
    },
    "order_items": {"price": "DECIMAL(12,2)", "freight_value": "DECIMAL(12,2)"},
    "order_payments": {"payment_value": "DECIMAL(12,2)"},
    "order_reviews": {"review_score": "INTEGER"},
}


def connect() -> duckdb.DuckDBPyConnection:
    """Load the CSVs into an in-memory DuckDB database."""
    missing = [f for f in FILES.values() if not (DATA_DIR / f).exists()]
    if missing:
        raise FileNotFoundError(
            f"Missing in {DATA_DIR}: {', '.join(missing)}. Run: python src/run.py"
        )
    con = duckdb.connect()
    for table, file in FILES.items():
        casts = ", ".join(f"{col}::{t} AS {col}" for col, t in TYPES.get(table, {}).items())
        replace = f" REPLACE ({casts})" if casts else ""
        path = (DATA_DIR / file).as_posix().replace("'", "''")
        con.execute(
            f"""CREATE TABLE {table} AS SELECT *{replace}
                FROM read_csv('{path}', header = true, all_varchar = true,
                              quote = '"', escape = '"')"""
        )
    return con


QUERIES = {
    # ---------- 1. Orders ----------
    "period": """
        SELECT min(order_purchase_timestamp) AS first, max(order_purchase_timestamp) AS last
        FROM orders""",
    "order_status": """
        SELECT order_status AS status,
               count(*) AS orders,
               count(*) FILTER (WHERE order_delivered_customer_date IS NULL) AS no_delivery_date
        FROM orders GROUP BY 1 ORDER BY 2 DESC""",
    "review_by_status": """
        SELECT order_status AS status, avg(review_score) AS avg_score, count(*) AS reviews
        FROM orders JOIN order_reviews USING (order_id) GROUP BY 1 ORDER BY 2""",
    "undelivered_by_month": """
        SELECT date_trunc('month', order_purchase_timestamp)::DATE AS month,
               count(*) AS orders,
               count(*) FILTER (WHERE order_status <> 'delivered'
                                OR order_delivered_customer_date IS NULL) AS flagged,
               100.0 * flagged / count(*) AS pct
        FROM orders GROUP BY 1 ORDER BY 1""",
    "date_conflicts": """
        SELECT * FROM (
            SELECT 1 AS n, 'Delivered, but no delivery date' AS problem, count(*) AS orders FROM orders
            WHERE order_status = 'delivered' AND order_delivered_customer_date IS NULL
            UNION ALL
            SELECT 2, 'Canceled, but has a delivery date', count(*) FROM orders
            WHERE order_status = 'canceled' AND order_delivered_customer_date IS NOT NULL
            UNION ALL
            SELECT 3, 'Delivered, but never approved', count(*) FROM orders
            WHERE order_status = 'delivered' AND order_approved_at IS NULL
            UNION ALL
            SELECT 4, 'Reached the customer before the carrier', count(*) FROM orders
            WHERE order_delivered_customer_date < order_delivered_carrier_date
            UNION ALL
            SELECT 5, 'Handed to the carrier before approval', count(*) FROM orders
            WHERE order_delivered_carrier_date < order_approved_at
        ) ORDER BY n""",
    "flagged_orders": """
        SELECT order_id, order_status, order_purchase_timestamp,
               order_delivered_customer_date, order_estimated_delivery_date
        FROM orders
        WHERE order_status <> 'delivered' OR order_delivered_customer_date IS NULL
        ORDER BY order_purchase_timestamp""",
    # ---------- 2. Products ----------
    "category_sales": """
        SELECT coalesce(t.product_category_name_english, p.product_category_name,
                        '(no category)') AS category,
               CASE WHEN p.product_category_name IS NULL THEN 'no category'
                    WHEN t.product_category_name IS NULL THEN 'no translation'
                    ELSE 'ok' END AS state,
               count(DISTINCT p.product_id) AS products,
               count(i.order_id) AS items_sold,
               coalesce(sum(i.price), 0)::DOUBLE AS revenue
        FROM products p
        LEFT JOIN translation t USING (product_category_name)
        LEFT JOIN order_items i USING (product_id)
        GROUP BY 1, 2 ORDER BY revenue DESC""",
    "flagged_products": """
        SELECT p.product_id, p.product_category_name,
               CASE WHEN p.product_category_name IS NULL THEN 'no category'
                    ELSE 'no translation' END AS problem,
               count(i.order_id) AS items_sold, coalesce(sum(i.price), 0)::DOUBLE AS revenue
        FROM products p
        LEFT JOIN translation t USING (product_category_name)
        LEFT JOIN order_items i USING (product_id)
        WHERE t.product_category_name IS NULL
        GROUP BY ALL ORDER BY revenue DESC""",
    # ---------- 3. Payments and reviews ----------
    "payment_rows": """
        SELECT payment_rows, count(*) AS orders
        FROM (SELECT count(*) AS payment_rows FROM order_payments GROUP BY order_id)
        GROUP BY 1 ORDER BY 1""",
    "payment_mix": """
        SELECT mix, count(*) AS orders FROM (
            SELECT string_agg(DISTINCT replace(payment_type, '_', ' '), ' + '
                              ORDER BY replace(payment_type, '_', ' ')) AS mix
            FROM order_payments GROUP BY order_id HAVING count(*) > 1)
        GROUP BY 1 ORDER BY 2 DESC""",
    "join_trap": """
        SELECT (SELECT sum(price) FROM order_items)::DOUBLE AS correct,
               (SELECT sum(price) FROM order_items
                JOIN order_payments USING (order_id))::DOUBLE AS inflated""",
    "odd_payments": """
        SELECT (SELECT count(*) FROM order_payments WHERE payment_value = 0) AS zero_value,
               (SELECT count(*) FROM order_payments
                WHERE payment_type = 'not_defined') AS undefined_type,
               (SELECT count(*) FROM orders
                ANTI JOIN order_payments USING (order_id)) AS orders_without_payment""",
    "review_issues": """
        WITH per_order AS (SELECT order_id, count(*) AS n, count(DISTINCT review_score) AS scores
                           FROM order_reviews GROUP BY 1),
             per_review AS (SELECT review_id, count(*) AS n FROM order_reviews GROUP BY 1)
        SELECT (SELECT count(*) FROM per_order WHERE n > 1) AS orders_multi,
               (SELECT count(*) FROM per_order WHERE n > 1 AND scores > 1) AS orders_conflict,
               (SELECT count(*) FROM per_review WHERE n > 1) AS ids_reused,
               (SELECT count(*) FROM orders ANTI JOIN order_reviews USING (order_id)) AS orders_none""",
    "flagged_reviews": """
        SELECT order_id, review_id, review_score, review_creation_date, review_answer_timestamp
        FROM order_reviews
        WHERE order_id IN (SELECT order_id FROM order_reviews GROUP BY 1 HAVING count(*) > 1)
        ORDER BY order_id, review_answer_timestamp""",
    "flagged_payments": """
        SELECT order_id, count(*) AS payment_rows,
               string_agg(DISTINCT payment_type, ' + ' ORDER BY payment_type) AS types,
               sum(payment_value)::DOUBLE AS total_paid
        FROM order_payments GROUP BY 1 HAVING count(*) > 1 ORDER BY 2 DESC, 1""",
    # ---------- 4. Customers ----------
    "repeat_rates": """
        WITH o AS (SELECT c.customer_unique_id AS person, o.customer_id, o.order_status,
                          o.order_purchase_timestamp::DATE AS day
                   FROM orders o JOIN customers c USING (customer_id)),
             by_id AS (SELECT customer_id, count(*) AS n FROM o GROUP BY 1),
             by_person AS (SELECT person, count(*) AS n, count(DISTINCT day) AS days,
                                  count(*) FILTER (WHERE order_status = 'delivered') AS delivered
                           FROM o GROUP BY 1)
        SELECT 'customer_id' AS method, count(*) AS customers,
               count(*) FILTER (WHERE n > 1) AS repeaters FROM by_id
        UNION ALL SELECT 'all', count(*), count(*) FILTER (WHERE n > 1) FROM by_person
        UNION ALL SELECT 'delivered', count(*) FILTER (WHERE delivered > 0),
                         count(*) FILTER (WHERE delivered > 1) FROM by_person
        UNION ALL SELECT 'days', count(*), count(*) FILTER (WHERE days > 1) FROM by_person""",
    "orders_per_customer": """
        SELECT orders, count(*) AS customers FROM (
            SELECT count(*) AS orders FROM orders JOIN customers USING (customer_id)
            GROUP BY customer_unique_id)
        GROUP BY 1 ORDER BY 1""",
    "return_gap": """
        WITH seq AS (
            SELECT order_purchase_timestamp::DATE AS day,
                   lead(day) OVER w AS next_day, row_number() OVER w AS n
            FROM orders JOIN customers USING (customer_id)
            WINDOW w AS (PARTITION BY customer_unique_id ORDER BY order_purchase_timestamp, order_id))
        SELECT CASE WHEN gap = 0 THEN 'Same day' WHEN gap <= 7 THEN '1–7 days'
                    WHEN gap <= 30 THEN '8–30 days' WHEN gap <= 90 THEN '31–90 days'
                    WHEN gap <= 180 THEN '91–180 days' WHEN gap <= 365 THEN '181–365 days'
                    ELSE 'Over a year' END AS bucket,
               min(gap) AS sort, count(*) AS customers
        FROM (SELECT date_diff('day', day, next_day) AS gap FROM seq
              WHERE n = 1 AND next_day IS NOT NULL)
        GROUP BY 1 ORDER BY 2""",
}


def table_overview(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Rows, columns and empty cells for each file."""
    rows = []
    for table, file in FILES.items():
        cols = [r[0] for r in con.execute(f"DESCRIBE {table}").fetchall()]
        counts = con.execute(
            f"SELECT count(*), {', '.join(f'count(*) - count({c})' for c in cols)} FROM {table}"
        ).fetchone()
        empty = {c: n for c, n in zip(cols, counts[1:]) if n}
        rows.append({
            "file": file,
            "rows": counts[0],
            "columns": len(cols),
            "empty_cells": sum(empty.values()),
            "columns_with_gaps": ", ".join(f"{c} ({n:,})" for c, n in empty.items()) or "none",
        })
    return pd.DataFrame(rows)


def run_checks() -> dict[str, pd.DataFrame]:
    """Run every check and return {name: DataFrame}."""
    con = connect()
    try:
        results = {name: con.execute(sql).df() for name, sql in QUERIES.items()}
        results["overview"] = table_overview(con)
        return results
    finally:
        con.close()


if __name__ == "__main__":
    for name, df in run_checks().items():
        print(f"\n=== {name} ({len(df):,} rows) ===")
        print(df.head(10).to_string(index=False))
