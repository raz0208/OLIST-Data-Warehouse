"""Predict, when an order is placed, the risk that it will be delivered late.

Trained on delivered orders bought before April 2018 and tested on the later ones,
so the test measures how well it would have worked on future orders.
"""
from dataclasses import dataclass

import duckdb
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.inspection import permutation_importance
from sklearn.metrics import roc_auc_score

from queries import DB_FILE

CUTOFF = "2018-04-01"
CATEGORICAL = ["customer_state", "seller_state", "category"]
FEATURES = CATEGORICAL + ["same_state", "purchase_month", "items", "sellers",
                          "price", "freight", "weight_g", "promised_days"]
LABELS = {
    "customer_state": "Customer state", "seller_state": "Seller state", "category": "Category",
    "same_state": "Seller in the same state", "purchase_month": "Month of purchase",
    "items": "Number of items", "sellers": "Number of sellers", "price": "Order value",
    "freight": "Freight", "weight_g": "Weight", "promised_days": "Days promised",
}

# One row per delivered order, with what is known when the order is placed.
# The seller and category are those of the most expensive item.
ORDERS_SQL = """
SELECT any_value(d.date)                       AS purchase_date,
       any_value(d.month)                      AS purchase_month,
       any_value(c.state)                      AS customer_state,
       arg_max(s.state, f.price)               AS seller_state,
       arg_max(p.category_en, f.price)         AS category,
       count(*)                                AS items,
       count(DISTINCT f.seller_key)            AS sellers,
       sum(f.price)::DOUBLE                    AS price,
       sum(f.freight_value)::DOUBLE            AS freight,
       sum(p.weight_g)                         AS weight_g,
       any_value(f.delivery_days - f.delay_days) AS promised_days,
       any_value(f.is_late)                    AS is_late
FROM fact_order_items f
JOIN dim_date d      ON d.date_key = f.purchase_date_key
JOIN dim_customers c USING (customer_key)
JOIN dim_sellers s   USING (seller_key)
JOIN dim_products p  USING (product_key)
WHERE f.is_late IS NOT NULL
GROUP BY f.order_id
ORDER BY f.order_id  -- a fixed row order makes training repeatable
"""


@dataclass
class LateModel:
    model: HistGradientBoostingClassifier
    options: dict            # the values each categorical feature can take
    auc: float               # 0.5 = guessing, 1.0 = perfect
    base_rate: float         # share of late orders in the test period
    overall_rate: float      # share of late orders in all delivered orders
    top10_capture: float     # share of late orders found in the riskiest 10% of orders
    top10_rate: float        # share of late orders among the riskiest 10%
    test_orders: int
    importance: pd.Series


def prepare(df: pd.DataFrame, options: dict) -> pd.DataFrame:
    df = df.assign(same_state=(df["customer_state"] == df["seller_state"]).astype(int))
    for col in CATEGORICAL:
        df[col] = pd.Categorical(df[col], categories=options[col])
    return df[FEATURES]


def train() -> LateModel:
    with duckdb.connect(str(DB_FILE), read_only=True) as con:
        df = con.execute(ORDERS_SQL).df()
    options = {col: sorted(df[col].dropna().unique()) for col in CATEGORICAL}
    X, y = prepare(df, options), df["is_late"].astype(int)
    past = df["purchase_date"] < pd.Timestamp(CUTOFF)

    model = HistGradientBoostingClassifier(max_iter=200, learning_rate=0.1,
                                           categorical_features="from_dtype", random_state=0)
    model.fit(X[past], y[past])

    risk = model.predict_proba(X[~past])[:, 1]
    actual = y[~past].to_numpy()
    top = risk >= np.quantile(risk, 0.9)
    sample = X[~past].sample(min(5000, (~past).sum()), random_state=0)
    imp = permutation_importance(model, sample, y[sample.index], scoring="roc_auc",
                                 n_repeats=3, random_state=0)
    return LateModel(
        model=model, options=options,
        auc=roc_auc_score(actual, risk),
        base_rate=actual.mean(),
        overall_rate=y.mean(),
        top10_capture=actual[top].sum() / actual.sum(),
        top10_rate=actual[top].mean(),
        test_orders=len(actual),
        importance=pd.Series(imp.importances_mean, index=[LABELS[f] for f in FEATURES]).sort_values(),
    )


def late_risk(lm: LateModel, order: dict) -> float:
    """Chance that one order will arrive late, from 0 to 1."""
    return float(lm.model.predict_proba(prepare(pd.DataFrame([order]), lm.options))[0, 1])
