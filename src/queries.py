"""Run the queries of sql/queries.sql on the warehouse, with optional filters."""
import re
from contextlib import contextmanager
from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DB_FILE = ROOT / "olist_dwh.duckdb"
QUERIES_FILE = ROOT / "sql" / "queries.sql"


def load_queries() -> dict[str, str]:
    """Split queries.sql at its "-- name:" lines -> {name: sql}"""
    parts = re.split(r"^-- name: (\w+)\n", QUERIES_FILE.read_text(encoding="utf-8"), flags=re.M)
    # Keep each query up to its semicolon, without the section titles that follow it.
    return {name: sql[: sql.rindex(";") + 1] for name, sql in zip(parts[1::2], parts[2::2])}


def filter_options() -> dict[str, list]:
    """Values for the sidebar filters."""
    with duckdb.connect(str(DB_FILE), read_only=True) as con:
        return {col: [r[0] for r in con.execute(f"SELECT DISTINCT {col} FROM v_items ORDER BY 1").fetchall()]
                for col in ("year", "customer_state", "category")}


@contextmanager
def filtered(years=(), states=(), categories=()):
    """A read-only connection where the views only hold the selected data. Empty filter = all.

    Each view is copied into a filtered temporary table with the same name. DuckDB looks at
    temporary tables first, so the same SQL works unchanged with any filter.
    """
    conditions, params = [], []
    for column, values in (("year", years), ("customer_state", states)):
        if values:
            conditions.append(f"{column} IN ({', '.join('?' * len(values))})")
            params += values
    item_conditions, item_params = list(conditions), list(params)
    if categories:
        item_conditions.append(f"category IN ({', '.join('?' * len(categories))})")
        item_params += categories
        # Orders and payments have no category: keep the orders with at least one selected item.
        conditions.append("order_id IN (SELECT order_id FROM temp.v_items)")

    def where(parts):
        return f" WHERE {' AND '.join(parts)}" if parts else ""

    with duckdb.connect(str(DB_FILE), read_only=True) as con:
        db = con.execute("SELECT current_database()").fetchone()[0]
        con.execute(f"CREATE TEMP TABLE v_items AS SELECT * FROM {db}.main.v_items{where(item_conditions)}",
                    item_params)
        for view in ("v_orders", "v_payments", "v_reviews"):
            con.execute(f"CREATE TEMP TABLE {view} AS SELECT * FROM {db}.main.{view}{where(conditions)}", params)
        yield con


def run_queries(years=(), states=(), categories=()) -> dict[str, pd.DataFrame]:
    """Run every query of queries.sql on the selected data."""
    with filtered(years, states, categories) as con:
        return {name: con.execute(sql).df() for name, sql in load_queries().items()}
