"""Olist ETL: CSV files -> star schema in olist_dwh.duckdb

Run with: python src/etl.py   (safe to run again: every table is rebuilt)
"""
import sys
from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
DB_FILE = ROOT / "olist_dwh.duckdb"
SCHEMA_FILE = ROOT / "sql" / "schema.sql"
VIEWS_FILE = ROOT / "sql" / "views.sql"
REPORT_FILE = ROOT / "reconciliation_report.txt"

# The geolocation file is not loaded: the star schema does not use coordinates.
FILES = {
    "orders": "olist_orders_dataset.csv",
    "items": "olist_order_items_dataset.csv",
    "payments": "olist_order_payments_dataset.csv",
    "reviews": "olist_order_reviews_dataset.csv",
    "customers": "olist_customers_dataset.csv",
    "products": "olist_products_dataset.csv",
    "sellers": "olist_sellers_dataset.csv",
    "translation": "product_category_name_translation.csv",
}

DATE_COLUMNS = {
    "orders": ["order_purchase_timestamp", "order_approved_at", "order_delivered_carrier_date",
               "order_delivered_customer_date", "order_estimated_delivery_date"],
    "items": ["shipping_limit_date"],
    "reviews": ["review_creation_date", "review_answer_timestamp"],
}


# ---------- 1. Extract ----------
def extract() -> dict[str, pd.DataFrame]:
    """Read the CSVs as they are."""
    # RULE: zip codes are text, so they keep their leading zeros (01151, not 1151).
    zip_as_text = {"customer_zip_code_prefix": str, "seller_zip_code_prefix": str}
    # utf-8-sig removes the hidden BOM at the start of the translation file.
    return {name: pd.read_csv(DATA_DIR / file, dtype=zip_as_text, encoding="utf-8-sig")
            for name, file in FILES.items()}


# ---------- 2. Transform ----------
def add_surrogate_key(df: pd.DataFrame, key: str) -> pd.DataFrame:
    """Add an integer key: 1, 2, 3, ..."""
    df = df.reset_index(drop=True)
    df.insert(0, key, df.index + 1)
    return df


def lookup(fact: pd.DataFrame, other: pd.DataFrame, on: str) -> pd.DataFrame:
    """Left join that can never change the number of fact rows."""
    # RULE: "many_to_one" raises an error if the right side has duplicate keys.
    result = fact.merge(other, on=on, how="left", validate="many_to_one")
    assert len(result) == len(fact), f"Join on {on} changed the row count"
    return result


def date_key(dates: pd.Series) -> pd.Series:
    """2017-10-02 -> 20171002"""
    return dates.dt.strftime("%Y%m%d").astype(int)


def build_dim_date(data: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """One row per day, from the earliest to the latest date in the data."""
    columns = [data[table][col] for table, cols in DATE_COLUMNS.items() for col in cols]
    first, last = min(c.min() for c in columns), max(c.max() for c in columns)
    days = pd.Series(pd.date_range(first.normalize(), last.normalize(), freq="D"))
    return pd.DataFrame({
        "date_key": date_key(days),
        "date": days,
        "year": days.dt.year,
        "quarter": days.dt.quarter,
        "month": days.dt.month,
        "month_name": days.dt.month_name(),
        "day": days.dt.day,
        "day_of_week": days.dt.day_of_week + 1,
    })


def build_place_dim(df: pd.DataFrame, prefix: str, ids: list[str]) -> pd.DataFrame:
    """Customers and sellers have the same shape: ids + zip prefix, city, state."""
    df = df.rename(columns={f"{prefix}_zip_code_prefix": "zip_prefix",
                            f"{prefix}_city": "city", f"{prefix}_state": "state"})
    # RULE: city names are lowercase and stripped, state codes are uppercase.
    df["city"] = df["city"].str.strip().str.lower()
    df["state"] = df["state"].str.strip().str.upper()
    return add_surrogate_key(df[ids + ["zip_prefix", "city", "state"]], f"{prefix}_key")


def build_dim_products(products: pd.DataFrame, translation: pd.DataFrame) -> pd.DataFrame:
    df = lookup(products, translation, on="product_category_name")
    # RULE: a category that is missing or not in the translation file becomes 'unknown'.
    df["category_en"] = df["product_category_name_english"].fillna("unknown")
    df = df.rename(columns={
        "product_category_name": "category_pt", "product_weight_g": "weight_g",
        "product_length_cm": "length_cm", "product_height_cm": "height_cm",
        "product_width_cm": "width_cm",
    })
    columns = ["product_id", "category_pt", "category_en",
               "weight_g", "length_cm", "height_cm", "width_cm"]
    return add_surrogate_key(df[columns], "product_key")


def build_orders(orders: pd.DataFrame, reviews: pd.DataFrame,
                 dim_customers: pd.DataFrame) -> pd.DataFrame:
    """One row per order, with everything the two facts need from it."""
    # RULE: keep ALL orders, also canceled ones. Queries filter on order_status.
    df = lookup(orders, dim_customers[["customer_id", "customer_key"]], on="customer_id")
    df["purchase_date_key"] = date_key(df["order_purchase_timestamp"])

    # RULE: delivered = status 'delivered' AND a delivery date. Otherwise the measures are NULL.
    delivered = ((df["order_status"] == "delivered")
                 & df["order_delivered_customer_date"].notna())
    # RULE: compare dates, not times. The estimate is always stored as midnight, so comparing
    # times would count an order that arrived on the promised day as late.
    arrived = df["order_delivered_customer_date"].dt.normalize()
    bought = df["order_purchase_timestamp"].dt.normalize()
    promised = df["order_estimated_delivery_date"].dt.normalize()
    df["delivery_days"] = (arrived - bought).dt.days.where(delivered).astype("Int64")
    df["delay_days"] = (arrived - promised).dt.days.where(delivered).astype("Int64")
    df["is_late"] = (arrived > promised).astype("Int64").where(delivered)

    # RULE: several reviews for one order -> use the average, so no rows are duplicated.
    scores = reviews.groupby("order_id", as_index=False)["review_score"].mean()
    return lookup(df, scores, on="order_id")


def transform(raw: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    """Clean the data and build one DataFrame per warehouse table."""
    data = {name: df.copy() for name, df in raw.items()}  # keep raw for the reconciliation

    # RULE: parse all date columns to datetime.
    for table, columns in DATE_COLUMNS.items():
        for col in columns:
            data[table][col] = pd.to_datetime(data[table][col], format="%Y-%m-%d %H:%M:%S")

    dim_customers = build_place_dim(data["customers"], "customer",
                                    ["customer_id", "customer_unique_id"])
    dim_sellers = build_place_dim(data["sellers"], "seller", ["seller_id"])
    dim_products = build_dim_products(data["products"], data["translation"])
    orders = build_orders(data["orders"], data["reviews"], dim_customers)

    items = lookup(data["items"], orders, on="order_id")
    items = lookup(items, dim_products[["product_id", "product_key"]], on="product_id")
    items = lookup(items, dim_sellers[["seller_id", "seller_key"]], on="seller_id")

    # order_status is also kept here: 775 orders have no items and exist only in this fact.
    payments = lookup(data["payments"], orders, on="order_id")

    return {
        "dim_date": build_dim_date(data),
        "dim_customers": dim_customers,
        "dim_products": dim_products,
        "dim_sellers": dim_sellers,
        "fact_order_items": items[[
            "order_id", "order_item_id", "customer_key", "product_key", "seller_key",
            "purchase_date_key", "order_status", "price", "freight_value",
            "delivery_days", "delay_days", "is_late", "review_score"]],
        # RULE: review texts are kept as written (Portuguese). Blank comments become NULL.
        "fact_reviews": pd.DataFrame({
            "review_id": data["reviews"]["review_id"],
            "order_id": data["reviews"]["order_id"],
            "review_date_key": date_key(data["reviews"]["review_creation_date"]),
            "review_score": data["reviews"]["review_score"],
            "comment_title": data["reviews"]["review_comment_title"].str.strip().replace("", None),
            "comment_message": data["reviews"]["review_comment_message"].str.strip().replace("", None),
        }),
        "fact_payments": payments[[
            "order_id", "customer_key", "purchase_date_key", "order_status",
            "payment_sequential", "payment_type", "payment_installments", "payment_value"]],
    }


# ---------- 3. Load ----------
def load(con: duckdb.DuckDBPyConnection, tables: dict[str, pd.DataFrame]) -> None:
    """Rebuild the schema and fill it, dimensions first."""
    con.execute(SCHEMA_FILE.read_text(encoding="utf-8"))
    for name, df in tables.items():
        con.register("new_rows", df)
        con.execute(f"INSERT INTO {name} BY NAME SELECT * FROM new_rows")
        con.unregister("new_rows")
    con.execute(VIEWS_FILE.read_text(encoding="utf-8"))  # flat views used by sql/queries.sql


# ---------- 4. Reconcile ----------
def reconcile(con: duckdb.DuckDBPyConnection, raw: dict[str, pd.DataFrame]) -> bool:
    """Compare the CSVs with the warehouse, print and save a report. True if all checks pass."""
    def dwh(sql: str):
        return con.execute(sql).fetchone()[0]

    items, payments = raw["items"], raw["payments"]
    count, money = "{:,.0f}", "{:,.2f}"
    checks = [  # (section, check, expected value, warehouse value, number format)
        ("Row counts", "order_items -> fact_order_items", len(items),
         dwh("SELECT count(*) FROM fact_order_items"), count),
        ("Row counts", "payments -> fact_payments", len(payments),
         dwh("SELECT count(*) FROM fact_payments"), count),
        ("Row counts", "reviews -> fact_reviews", len(raw["reviews"]),
         dwh("SELECT count(*) FROM fact_reviews"), count),

        ("Totals (R$)", "price", items["price"].sum(),
         dwh("SELECT sum(price) FROM fact_order_items"), money),
        ("Totals (R$)", "freight_value", items["freight_value"].sum(),
         dwh("SELECT sum(freight_value) FROM fact_order_items"), money),
        ("Totals (R$)", "payment_value", payments["payment_value"].sum(),
         dwh("SELECT sum(payment_value) FROM fact_payments"), money),

        ("Distinct values", "orders with items", items["order_id"].nunique(),
         dwh("SELECT count(DISTINCT order_id) FROM fact_order_items"), count),
        ("Distinct values", "orders with payments", payments["order_id"].nunique(),
         dwh("SELECT count(DISTINCT order_id) FROM fact_payments"), count),
        ("Distinct values", "all orders (both facts together)", raw["orders"]["order_id"].nunique(),
         dwh("""SELECT count(*) FROM (SELECT order_id FROM fact_order_items
                                      UNION SELECT order_id FROM fact_payments)"""), count),
        ("Distinct values", "products", raw["products"]["product_id"].nunique(),
         dwh("SELECT count(DISTINCT product_id) FROM dim_products"), count),
        ("Distinct values", "sellers", raw["sellers"]["seller_id"].nunique(),
         dwh("SELECT count(DISTINCT seller_id) FROM dim_sellers"), count),
        ("Distinct values", "customers (customer_id)", raw["customers"]["customer_id"].nunique(),
         dwh("SELECT count(DISTINCT customer_id) FROM dim_customers"), count),
        ("Distinct values", "people (customer_unique_id)",
         raw["customers"]["customer_unique_id"].nunique(),
         dwh("SELECT count(DISTINCT customer_unique_id) FROM dim_customers"), count),
    ]

    # Every foreign key must be filled in and must exist in its dimension.
    foreign_keys = [
        ("fact_order_items", "customer_key", "dim_customers", "customer_key"),
        ("fact_order_items", "product_key", "dim_products", "product_key"),
        ("fact_order_items", "seller_key", "dim_sellers", "seller_key"),
        ("fact_order_items", "purchase_date_key", "dim_date", "date_key"),
        ("fact_payments", "customer_key", "dim_customers", "customer_key"),
        ("fact_payments", "purchase_date_key", "dim_date", "date_key"),
        ("fact_reviews", "review_date_key", "dim_date", "date_key"),
    ]
    for fact, fk, _, _ in foreign_keys:
        checks.append(("NULL foreign keys (expected 0)", f"{fact}.{fk}", 0,
                       dwh(f"SELECT count(*) FROM {fact} WHERE {fk} IS NULL"), count))
    for fact, fk, dim, pk in foreign_keys:
        checks.append(("Orphan keys (expected 0)", f"{fact}.{fk}", 0,
                       dwh(f"""SELECT count(*) FROM {fact} f LEFT JOIN {dim} d ON f.{fk} = d.{pk}
                               WHERE f.{fk} IS NOT NULL AND d.{pk} IS NULL"""), count))

    lines = ["OLIST DWH - RECONCILIATION REPORT", "=" * 80,
             f"{'':7}{'Check':<37}{'CSV':>18}{'DWH':>18}"]
    errors, section = 0, None
    for group, name, expected, actual, fmt in checks:
        if group != section:
            lines += ["", group]
            section = group
        # Compare to the cent. An empty table gives None, which is an error.
        ok = actual is not None and round(float(expected), 2) == round(float(actual), 2)
        errors += not ok
        shown = "NULL" if actual is None else fmt.format(actual)
        lines.append(f"{'OK' if ok else 'ERROR':<7}{name:<37}{fmt.format(expected):>18}{shown:>18}")
    lines += ["", "=" * 80,
              f"RESULT: {len(checks) - errors} of {len(checks)} checks OK, {errors} errors"]

    report = "\n".join(lines)
    print(report)
    REPORT_FILE.write_text(report + "\n", encoding="utf-8")
    return errors == 0


def main() -> None:
    print("Extracting...")
    raw = extract()
    print("Transforming...")
    tables = transform(raw)
    print("Loading...")
    with duckdb.connect(str(DB_FILE)) as con:
        load(con, tables)
        for name in tables:
            rows = con.execute(f"SELECT count(*) FROM {name}").fetchone()[0]
            print(f"  {name:<18}{rows:>9,} rows")
        print()
        all_ok = reconcile(con, raw)
    if not all_ok:
        sys.exit("Reconciliation failed: see reconciliation_report.txt")


if __name__ == "__main__":
    main()
