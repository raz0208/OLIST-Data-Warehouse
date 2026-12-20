"""Olist data check: exploratory dashboard. Run with: streamlit run src/dashboard.py"""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import eda

st.set_page_config(page_title="Olist data check", page_icon=":material/fact_check:", layout="wide")

# ---------- Look ----------
# One idea runs through every chart: orange is a problem record, gray is normal data.
DARK = st.context.theme.type == "dark"
C = (
    dict(problem="#e76624", second="#338ced", normal="#06510E", ink="#efefef",
         muted="#9c9c9c", grid="#303030", axis="#474747", surface="#191919")
    if DARK else
    dict(problem="#f47230", second="#257de0", normal="#06510E", ink="#191919",
         muted="#666666", grid="#e7e7e7", axis="#c2c2c2", surface="#ffffff")
)
FONT = "system-ui, -apple-system, 'Segoe UI', sans-serif"

st.html(f"""<style>
  .block-container {{ max-width: 1180px; padding-top: 3rem; }}
  .legend {{ display:flex; flex-wrap:wrap; gap:6px 20px; font-size:.875rem; color:{C['muted']}; }}
  .legend i {{ display:inline-block; width:11px; height:11px; border-radius:2px; margin-right:7px; }}
  .hero {{ font-size:3.5rem; font-weight:600; line-height:1.1; color:{C['ink']}; }}
  .hero-label {{ color:{C['muted']}; font-size:.95rem; }}
</style>""")


def show(fig: go.Figure, key: str, height: int) -> None:
    fig.update_layout(
        height=height, margin=dict(l=0, r=0, t=8, b=0), showlegend=False,
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family=FONT, size=13, color=C["muted"]),
        hoverlabel=dict(bgcolor=C["surface"], bordercolor=C["axis"],
                        font=dict(family=FONT, size=13, color=C["ink"])),
    )
    fig.update_xaxes(automargin=True)
    fig.update_yaxes(automargin=True)
    st.plotly_chart(fig, key=key, width="stretch", theme=None, config={"displayModeBar": False})


def bars(labels, values, key, colors=None, texts=None, hover=None) -> None:
    """Horizontal bars, first row on top, value printed at the tip."""
    labels, values = list(labels), list(values)
    texts = texts or [f"{v:,}" for v in values]
    fig = go.Figure(go.Bar(
        x=values, y=labels, orientation="h", text=texts, textposition="outside",
        textfont=dict(color=C["ink"]), cliponaxis=False,
        marker=dict(color=colors or C["problem"], cornerradius=4), width=0.6,
        customdata=hover or texts, hovertemplate="<b>%{customdata}</b><br>%{y}<extra></extra>",
    ))
    fig.update_xaxes(visible=False, range=[0, max(values) * 1.32], fixedrange=True)
    fig.update_yaxes(autorange="reversed", type="category", showgrid=False, ticksuffix="  ",
                     showline=True, linecolor=C["axis"], fixedrange=True)
    show(fig, key, 30 * len(labels) + 12)


def grid(groups, rows, cols, key, height) -> None:
    """Grid of squares, filled column by column. groups = [(label, squares, color, hover), ...]"""
    cells = [(i, f"<b>{hover}</b><br>{label}")
             for i, (label, n, _, hover) in enumerate(groups) for _ in range(n)]
    cells += [(None, "")] * (rows * cols - len(cells))
    z = [[cells[c * rows + r][0] for c in range(cols)] for r in range(rows)]
    text = [[cells[c * rows + r][1] for c in range(cols)] for r in range(rows)]
    k = len(groups)
    scale = [stop for i, g in enumerate(groups) for stop in ([i / k, g[2]], [(i + 1) / k, g[2]])]
    fig = go.Figure(go.Heatmap(
        z=z, text=text, colorscale=scale, zmin=-0.5, zmax=k - 0.5, showscale=False,
        xgap=2, ygap=2, hoverongaps=False, hovertemplate="%{text}<extra></extra>",
    ))
    fig.update_xaxes(visible=False, fixedrange=True)
    fig.update_yaxes(visible=False, autorange="reversed", fixedrange=True)
    show(fig, key, height)


def legend(*items) -> None:
    st.html('<div class="legend">' + "".join(
        f'<span><i style="background:{color}"></i>{label}</span>' for label, color in items
    ) + "</div>")


def hero(value: str, label: str) -> None:
    st.html(f'<div class="hero">{value}</div><div class="hero-label">{label}</div>')


def advice(text: str) -> None:
    st.info(f"**In the warehouse:** {text}", icon=":material/database:")


def table(label: str, df: pd.DataFrame, **kwargs) -> None:
    with st.expander(label):
        st.dataframe(df, hide_index=True, width="stretch", **kwargs)


# ---------- Data ----------
@st.cache_data(show_spinner="Reading the CSV files…")
def load() -> dict[str, pd.DataFrame]:
    return eda.run_checks()


try:
    d = load()
except FileNotFoundError as err:
    st.error(str(err))
    st.stop()

status = d["order_status"].set_index("status")
n_orders = int(status["orders"].sum())
n_flagged = len(d["flagged_orders"])

products = d["category_sales"]
no_cat = products[products["state"] == "no category"].iloc[0]
no_trans = products[products["state"] == "no translation"]
n_products = int(products["products"].sum())
n_bad_products = len(d["flagged_products"])

n_split = len(d["flagged_payments"])
n_paid = int(d["payment_rows"]["orders"].sum())
reviews = d["review_issues"].iloc[0]
trap = d["join_trap"].iloc[0]
odd = d["odd_payments"].iloc[0]

rates = d["repeat_rates"].set_index("method")
rates["pct"] = 100 * rates["repeaters"] / rates["customers"]

# ---------- Header ----------
st.title("Olist data check")
first, last = d["period"].loc[0, ["first", "last"]]
st.markdown(
    f"What to fix or work around in the raw files before building the warehouse. "
    f"Covers {n_orders:,} orders from {first:%B %Y} to {last:%B %Y}."
)

k1, k2, k3, k4, k5 = st.columns(5)
for col, label, value, note in [
    (k1, "Undelivered orders", f"{n_flagged:,}", f"{n_flagged / n_orders:.1%} of orders"),
    (k2, "Category problems", f"{n_bad_products:,}", f"{n_bad_products / n_products:.1%} of products"),
    (k3, "Split payments", f"{n_split:,}", f"{n_split / n_paid:.1%} of paid orders"),
    (k4, "Multiple reviews", f"{reviews.orders_multi:,}", f"{reviews.orders_multi / n_orders:.1%} of orders"),
    (k5, "Repeat customers", f"{rates.repeaters['all']:,}", f"{rates.pct['all']:.1f}% of customers"),
]:
    with col.container(border=True):
        st.metric(label, value)
        st.caption(note)

tab_orders, tab_products, tab_pay, tab_customers, tab_files = st.tabs(
    ["Orders", "Products", "Payments and reviews", "Customers", "Files"]
)

# ---------- 1. Orders ----------
with tab_orders:
    stopped = int(status.loc[["canceled", "unavailable"], "orders"].sum())
    open_ = n_flagged - stopped
    n_open, n_stopped = round(open_ / 100), round(stopped / 100)

    st.subheader(f"{n_flagged / n_orders:.0%} of orders have no completed delivery")
    st.caption("Each square is about 100 orders.")
    legend((f"No delivery recorded ({open_:,})", C["problem"]),
           (f"Canceled or unavailable ({stopped:,})", C["second"]),
           (f"Delivered ({n_orders - n_flagged:,})", C["normal"]))
    grid([("No delivery recorded", n_open, C["problem"], f"{open_:,} orders"),
          ("Canceled or unavailable", n_stopped, C["second"], f"{stopped:,} orders"),
          ("Delivered", round(n_orders / 100) - n_open - n_stopped, C["normal"],
           f"{n_orders - n_flagged:,} orders")],
         rows=10, cols=100, key="orders_grid", height=130)

    left, right = st.columns(2, gap="large")
    with left:
        st.subheader("Where those orders stopped")
        st.caption("Orders by final status, delivered left out")
        s = d["order_status"].query("status != 'delivered'")
        bars(s["status"].str.capitalize(), s["orders"], "status_bars")
    with right:
        st.subheader("Undelivered orders get poor reviews")
        st.caption("Average review score out of 5, for statuses with 100 or more reviews")
        r = d["review_by_status"].query("reviews >= 100")
        bars(r["status"].str.capitalize(), r["avg_score"], "review_bars",
             colors=[C["normal"] if x == "delivered" else C["problem"] for x in r["status"]],
             texts=[f"{v:.1f}" for v in r["avg_score"]],
             hover=[f"{v:.2f} from {n:,} reviews" for v, n in zip(r["avg_score"], r["reviews"])])

    left, right = st.columns(2, gap="large")
    with left:
        m = d["undelivered_by_month"].query("orders >= 500")
        st.subheader("The share has fallen since early 2017")
        st.caption("Undelivered orders, % of each month's orders. Months under 500 orders are left out.")
        fig = go.Figure(go.Scatter(
            x=m["month"], y=m["pct"], mode="lines", line=dict(color=C["problem"], width=2),
            customdata=m[["flagged", "orders"]],
            hovertemplate="<b>%{y:.1f}%</b><br>%{customdata[0]:,} of %{customdata[1]:,} orders<extra></extra>",
        ))
        end = m.iloc[-1]
        fig.add_scatter(x=[end["month"]], y=[end["pct"]], mode="markers+text", hoverinfo="skip",
                        marker=dict(size=9, color=C["problem"], line=dict(width=2, color=C["surface"])),
                        text=[f"{end['pct']:.1f}%"], textposition="top center",
                        textfont=dict(color=C["ink"]), cliponaxis=False)
        fig.update_layout(hovermode="x")
        fig.update_xaxes(showgrid=False, linecolor=C["axis"], showline=True, tickformat="%b %Y",
                         nticks=6, showspikes=True, spikemode="across", spikethickness=1,
                         spikedash="solid", spikecolor=C["axis"], fixedrange=True)
        fig.update_yaxes(rangemode="tozero", gridcolor=C["grid"], ticksuffix="%", nticks=5,
                         zeroline=False, fixedrange=True)
        show(fig, "month_line", 250)
    with right:
        st.subheader("Status and dates that disagree")
        st.caption("An order can appear in more than one row")
        st.dataframe(d["date_conflicts"][["problem", "orders"]], hide_index=True, width="stretch",
                     column_config={"problem": "Problem",
                                    "orders": st.column_config.NumberColumn("Orders", format="localized")})

    overdue = d["flagged_orders"]
    shipped = overdue[overdue["order_status"] == "shipped"]
    late = int((shipped["order_estimated_delivery_date"] < last).sum())
    advice(
        "Keep every order and add an `is_delivered` flag that needs both the status and the date. "
        "Use it for delivery times and delivered sales. "
        f"Don't read “shipped” as in transit: {late / len(shipped):.0%} of the {len(shipped):,} shipped orders were already "
        "past their estimated delivery date when the data ends."
    )
    table("See the numbers by status", d["order_status"])
    table("See the numbers by month", d["undelivered_by_month"])
    table(f"See all {n_flagged:,} orders", overdue)

# ---------- 2. Products ----------
with tab_products:
    total_rev = products["revenue"].sum()
    rank = int((products["revenue"] > no_cat["revenue"]).sum()) + 1
    left, right = st.columns([3, 2], gap="large")
    with left:
        st.subheader(f"Uncategorized products would rank {rank} of {len(products)} by sales")
        st.caption("Item sales in R$ thousands, excluding freight. Top 25 categories.")
        top = products.head(25)
        bars(top["category"].str.replace("_", " "), top["revenue"], "category_bars",
             colors=[C["normal"] if x == "ok" else C["problem"] for x in top["state"]],
             texts=[f"{v / 1000:,.0f}" for v in top["revenue"]],
             hover=[f"R$ {v:,.0f} from {n:,} items" for v, n in zip(top["revenue"], top["items_sold"])])
    with right:
        hero(f"R$ {no_cat['revenue'] / 1000:,.0f}K",
             f"sold from {no_cat['products']:,} products with no category "
             f"({no_cat['revenue'] / total_rev:.1%} of item sales)")
        st.markdown("These products also have no name length, description length or photo count, "
                    "so nothing else in the file can tell you the category.")
        st.subheader("Not in the translation file")
        st.caption(f"{len(no_trans)} categories, {int(no_trans['products'].sum())} products")
        suggested = {"pc_gamer": "pc_gamer",
                     "portateis_cozinha_e_preparadores_de_alimentos": "portable_kitchen_food_processors"}
        for row in no_trans.itertuples():
            st.markdown(f"`{row.category}`  \n{row.products} products. "
                        f"Suggested name: `{suggested.get(row.category, 'to be decided')}`")
    advice("Label missing categories `unknown` and add the missing translations by hand. "
           "Use a `LEFT JOIN` to the translation file: an inner join drops all "
           f"{n_bad_products:,} products and R$ {no_cat['revenue'] + no_trans['revenue'].sum():,.0f} of sales.")
    table(f"See all {len(products)} categories", products)
    table(f"See all {n_bad_products:,} products", d["flagged_products"])

# ---------- 3. Payments and reviews ----------
with tab_pay:
    extra = trap["inflated"] - trap["correct"]
    left, right = st.columns([2, 3], gap="large")
    with left:
        hero(f"+R$ {extra / 1000:,.0f}K",
             f"of sales that don't exist ({extra / trap['correct']:.1%} too high) "
             "if you join order items straight to payments")
    with right:
        st.caption("Total item sales, R$ millions")
        bars(["Items only", "Items joined to payments"], [trap["correct"], trap["inflated"]], "trap_bars",
             colors=[C["normal"], C["problem"]],
             texts=[f"{trap[c] / 1e6:.2f}" for c in ("correct", "inflated")],
             hover=[f"R$ {trap[c]:,.0f}" for c in ("correct", "inflated")])
        st.markdown("Each extra payment row repeats the order's items, so their price is counted again.")

    left, right = st.columns(2, gap="large")
    with left:
        p = d["payment_rows"]
        st.subheader("Most split orders have two payments")
        st.caption(f"Orders by number of payment rows. The other {int(p.orders[p.payment_rows == 1].sum()):,} "
                   "have one.")
        more = p[p["payment_rows"] > 1]
        counts = [int(more.orders[more.payment_rows == n].sum()) for n in (2, 3, 4)]
        bars(["2 rows", "3 rows", "4 rows", f"5 to {more.payment_rows.max()} rows"],
             counts + [int(more.orders[more.payment_rows > 4].sum())], "payment_rows")
    with right:
        st.subheader("Most split orders include a voucher")
        st.caption("Orders with several payment rows, by payment types used")
        mix = d["payment_mix"]
        bars(mix["mix"].str.capitalize(), mix["orders"], "payment_mix")

    st.subheader("Reviews are not one per order either")
    for col, label, value, note in zip(
        st.columns(4),
        ["Orders with several reviews", "With different scores", "Review IDs on several orders", "Orders with no review"],
        [reviews.orders_multi, reviews.orders_conflict, reviews.ids_reused, reviews.orders_none],
        ["2 or 3 reviews each", "so picking one changes the average",
         "so review_id alone is not a key", f"{reviews.orders_none / n_orders:.1%} of orders"],
    ):
        col.metric(label, f"{value:,}")
        col.caption(note)

    advice("Sum payments to one row per order before joining. For reviews, keep the latest answer per "
           "order, and use `review_id` plus `order_id` as the key. "
           f"Also check {odd.zero_value} payments of R$ 0, {odd.undefined_type} with type `not_defined` "
           f"and {odd.orders_without_payment} order with no payment.")
    table(f"See all {n_split:,} orders with several payments", d["flagged_payments"])
    table(f"See all {len(d['flagged_reviews']):,} reviews on orders with several", d["flagged_reviews"])

# ---------- 4. Customers ----------
with tab_customers:
    st.subheader("The wrong ID hides every repeat customer")
    st.markdown("`customer_id` is new for each order. `customer_unique_id` identifies the person.")
    options = {"all": "All orders", "delivered": "Delivered orders only", "days": "Different days only"}
    choice = st.segmented_control(
        "What counts as a repeat purchase", list(options), default="all",
        format_func=options.get, help="“Different days only” ignores extra orders placed on the same day.",
    ) or "all"
    r = rates.loc[choice]
    per_thousand = round(r["pct"] * 10)

    left, right = st.columns(2, gap="large")
    with left:
        hero("0.0%", "repeat rate using customer_id")
        grid([("One order", 1000, C["normal"], f"{rates.customers['customer_id']:,} IDs")],
             rows=20, cols=50, key="grid_wrong", height=230)
    with right:
        hero(f"{r['pct']:.1f}%", "repeat rate using customer_unique_id")
        grid([("Repeat customers", per_thousand, C["problem"], f"{int(r['repeaters']):,} people"),
              ("One-time customers", 1000 - per_thousand, C["normal"],
               f"{int(r['customers'] - r['repeaters']):,} people")],
             rows=20, cols=50, key="grid_right", height=230)
    legend(("Repeat customers", C["problem"]), ("One-time customers", C["normal"]))
    st.caption(f"Each grid is 1,000 squares, scaled to all customers. On the right, "
               f"{int(r['repeaters']):,} of {int(r['customers']):,} people are repeat customers.")

    left, right = st.columns(2, gap="large")
    with left:
        o = d["orders_per_customer"]
        st.subheader("Few customers go past two orders")
        st.caption("Repeat customers by number of orders, all orders")
        most = int(o["orders"].max())
        bars(["2 orders", "3 orders", "4 orders", f"5 to {most} orders"],
             [int(o.customers[o.orders == n].sum()) for n in (2, 3, 4)]
             + [int(o.customers[o.orders > 4].sum())], "orders_per_customer")
    with right:
        g = d["return_gap"]
        same_day = int(g.customers[g.bucket == "Same day"].iloc[0])
        st.subheader(f"{same_day / g['customers'].sum():.0%} of second orders came the same day")
        st.caption("Repeat customers by time from first to second order, all orders")
        bars(g["bucket"], g["customers"], "return_gap")

    advice("Build the customer dimension on `customer_unique_id` and keep `customer_id` only to join orders. "
           f"Agree on one definition of “repeat” first: it moves the rate between {rates.pct['days']:.1f}% "
           f"and {rates.pct['all']:.1f}%.")
    defs = rates.drop(index="customer_id").rename(index=options).reset_index()
    table("See the repeat rate by definition",
          defs.rename(columns={"method": "Definition", "customers": "Customers",
                               "repeaters": "Repeat customers", "pct": "Repeat rate (%)"}).round(2))

# ---------- 5. Files ----------
with tab_files:
    st.subheader("Eight data files and one translation file")
    st.caption("Empty cells are counted before any cleaning")
    st.dataframe(
        d["overview"], hide_index=True, width="stretch",
        column_config={
            "file": st.column_config.TextColumn("File", width=290),
            "rows": st.column_config.NumberColumn("Rows", format="localized"),
            "columns": "Columns",
            "empty_cells": st.column_config.NumberColumn("Empty cells", format="localized"),
            "columns_with_gaps": st.column_config.TextColumn("Columns with empty cells", width="large"),
        })
    st.markdown("Most empty cells are review titles and messages, which customers could leave blank. "
                "Empty delivery dates and product categories are the ones that need a rule.")
