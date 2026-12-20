"""Check every query in sql/queries.sql against the same numbers calculated with pandas from the CSVs.

Run with: python tests/test_queries.py
"""
import sys
import time
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from queries import load_queries  # noqa: E402


def read(name: str, **kwargs) -> pd.DataFrame:
    return pd.read_csv(ROOT / "data" / name, encoding="utf-8-sig", **kwargs)


def expected_results() -> dict[str, pd.DataFrame]:
    """The same answers, worked out without the warehouse."""
    dates = ["order_purchase_timestamp", "order_delivered_customer_date", "order_estimated_delivery_date"]
    orders = read("olist_orders_dataset.csv", parse_dates=dates)
    orders = orders[~orders.order_status.isin(["canceled", "unavailable"])].copy()
    customers = read("olist_customers_dataset.csv").set_index("customer_id")
    orders["state"] = orders.customer_id.map(customers.customer_state)
    orders["person"] = orders.customer_id.map(customers.customer_unique_id)
    orders["day"] = orders.order_purchase_timestamp.dt.normalize()
    orders["month"] = orders.day.dt.to_period("M").dt.to_timestamp()
    arrived = orders.order_delivered_customer_date.dt.normalize().where(orders.order_status == "delivered")
    orders["days"] = (arrived - orders.day).dt.days
    orders["delay"] = (arrived - orders.order_estimated_delivery_date.dt.normalize()).dt.days
    orders["late"] = (orders.delay > 0).astype(float).where(orders.delay.notna()) * 100
    reviews = read("olist_order_reviews_dataset.csv").groupby("order_id").review_score.mean()
    orders["score"] = orders.order_id.map(reviews)

    items = read("olist_order_items_dataset.csv").merge(
        orders[["order_id", "state", "month", "score"]], on="order_id")
    sellers = read("olist_sellers_dataset.csv").set_index("seller_id").seller_state
    names = read("product_category_name_translation.csv").set_index("product_category_name").iloc[:, 0]
    products = read("olist_products_dataset.csv").set_index("product_id").product_category_name.map(names)
    items["category"] = items.product_id.map(products).fillna("unknown")
    items["same"] = items.seller_id.map(sellers) == items.state
    payments = read("olist_order_payments_dataset.csv")
    payments = payments[payments.order_id.isin(orders.order_id)]
    orders = orders[orders.order_id.isin(items.order_id)]

    def sales(by):
        g = items.groupby(by)
        out = g.agg(revenue=("price", "sum"), orders=("order_id", "nunique")).reset_index()
        return out.assign(aov=out.revenue / out.orders)

    def share(s):
        return 100 * s / s.sum()

    done, rated = orders[orders.days.notna()], orders[orders.score.notna()]
    both = done[done.score.notna()]
    state = sales("state")
    cat = sales("category")
    trade = items.groupby("same").agg(items=("price", "size"), revenue=("price", "sum"),
                                      avg_freight=("freight_value", "mean")).reset_index()
    per_cat = items[items.score.notna()].drop_duplicates(["order_id", "category"])
    bucket = pd.cut(both.delay, [-np.inf, -8, -1, 0, 3, 7, np.inf], labels=[
        "Over 7 days early", "1 to 7 days early", "On the estimated day",
        "1 to 3 days late", "4 to 7 days late", "Over 7 days late"]).astype(str)
    person = orders.groupby("person").agg(orders=("order_id", "size"), days=("day", "nunique"))
    pay = payments.groupby("payment_type").payment_value.agg(["size", "sum"]).reset_index()
    card = payments[payments.payment_type == "credit_card"]
    card = card.groupby(card.payment_installments.clip(lower=1)).payment_value.agg(["size", "mean"])

    def rating(df, by):
        return df.groupby(by).score.agg(["mean", "size"]).reset_index()

    return {
        "overview": pd.DataFrame([[items.price.sum(), items.order_id.nunique(), len(items),
                                   items.price.sum() / items.order_id.nunique()]]),
        "sales_by_month": sales("month"),
        "category_share": cat[["category", "revenue"]].assign(p=share(cat.revenue)),
        "purchases_by_state": state[["state", "orders", "revenue"]].assign(p=share(state.orders)),
        "in_out_state": pd.DataFrame({"t": trade.same.map({True: "In-state", False: "Out-of-state"}),
                                      "n": trade["items"], "p": share(trade["items"]),
                                      "r": trade.revenue, "f": trade.avg_freight}),
        "in_state_by_state": items.groupby("state").same.agg(["size", lambda s: 100 * s.mean()]).reset_index(),
        "delivery_overview": pd.DataFrame([[len(done), done.days.mean(), done.late.mean()]]),
        "delivery_by_state": done.groupby("state").agg(
            n=("days", "size"), d=("days", "mean"), p=("late", "mean")).reset_index(),
        "late_by_month": done.groupby("month").late.agg(["size", "mean"]).reset_index(),
        "rating_by_category": rating(per_cat, "category"),
        "rating_by_state": rating(rated, "state"),
        "delay_correlation": pd.DataFrame([[both.score.mean(), both.delay.corr(both.score),
                                            both.days.corr(both.score)]]),
        "rating_by_delay": rating(both.assign(b=bucket), "b"),
        "repeat_rate": pd.DataFrame([[len(person), (person.days > 1).sum(),
                                      100 * (person.days > 1).mean(), 100 * (person.orders > 1).mean()]]),
        "payment_methods": pd.DataFrame({"t": pay.payment_type, "n": pay["size"],
                                         "p": share(pay["size"]), "v": pay["sum"]}),
        "installments": card.reset_index(),
    }


def same(actual: pd.DataFrame, expected: pd.DataFrame) -> bool:
    """Equal values in every column. The row order is ignored, numbers may differ by rounding only."""
    if actual.shape != expected.shape:
        return False
    a, e = (df.set_axis(range(df.shape[1]), axis=1).sort_values(0).reset_index(drop=True)
            for df in (actual, expected))
    return all(
        np.allclose(a[c].astype(float), e[c].astype(float), rtol=1e-9, atol=1e-6)
        if pd.api.types.is_numeric_dtype(e[c]) else (a[c] == e[c]).all()
        for c in a
    )


def main() -> None:
    queries, expected = load_queries(), expected_results()
    if set(queries) != set(expected):
        sys.exit(f"Queries without a test, or tests without a query: {set(queries) ^ set(expected)}")
    errors = 0
    with duckdb.connect(str(ROOT / "olist_dwh.duckdb"), read_only=True) as con:
        for name, sql in queries.items():
            start = time.perf_counter()
            result = con.execute(sql).df()
            ms = 1000 * (time.perf_counter() - start)
            ok = same(result, expected[name])
            errors += not ok
            print(f"{'OK' if ok else 'ERROR':<7}{name:<22}{len(result):>4} rows {ms:>7.0f} ms")
    print(f"\n{len(queries) - errors} of {len(queries)} queries OK")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
