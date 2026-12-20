"""Olist management dashboard. Run with: streamlit run src/app.py"""
import duckdb
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import queries as q

st.set_page_config(page_title="Olist sales dashboard", page_icon=":material/storefront:", layout="wide")

# ---------- Look ----------
DARK = st.context.theme.type == "dark"
C = (
    dict(main="#338ced", second="#e76624", ink="#efefef", muted="#9c9c9c",
         grid="#303030", axis="#474747", surface="#191919")
    if DARK else
    dict(main="#257de0", second="#f47230", ink="#191919", muted="#666666",
         grid="#e7e7e7", axis="#c2c2c2", surface="#ffffff")
)
# One hue from "low" to "high". In dark mode low values fade into the dark background.
RAMP = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]
if DARK:
    RAMP = RAMP[::-1]
FONT = "system-ui, -apple-system, 'Segoe UI', sans-serif"

# Brazil as a tile map: state -> (column, row)
TILES = {
    "RR": (1, 0), "AP": (3, 0),
    "AM": (1, 1), "PA": (2, 1), "MA": (3, 1), "CE": (4, 1), "RN": (5, 1),
    "AC": (0, 2), "RO": (1, 2), "TO": (2, 2), "PI": (3, 2), "PE": (4, 2), "PB": (5, 2),
    "MT": (1, 3), "GO": (2, 3), "BA": (3, 3), "SE": (4, 3), "AL": (5, 3),
    "MS": (1, 4), "DF": (2, 4), "MG": (3, 4), "ES": (4, 4),
    "PR": (1, 5), "SP": (2, 5), "RJ": (3, 5), "SC": (1, 6), "RS": (1, 7),
}

st.html(f"""<style>
  .block-container {{ max-width: 1240px; padding-top: 3rem; }}
  [data-testid=stMetricValue] {{ font-size:1.3rem; }}
  .legend {{ display:flex; flex-wrap:wrap; gap:6px 20px; font-size:.875rem; color:{C['muted']}; }}
  .legend i {{ display:inline-block; width:11px; height:11px; border-radius:2px; margin-right:7px; }}
</style>""")


def show(fig: go.Figure, key: str, height: int) -> None:
    fig.update_layout(
        height=height, margin=dict(l=0, r=0, t=12, b=0), showlegend=False,
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family=FONT, size=13, color=C["muted"]),
        hoverlabel=dict(bgcolor=C["surface"], bordercolor=C["axis"],
                        font=dict(family=FONT, size=13, color=C["ink"])),
    )
    fig.update_xaxes(automargin=True, fixedrange=True)
    fig.update_yaxes(automargin=True, fixedrange=True)
    st.plotly_chart(fig, key=key, width="stretch", theme=None, config={"displayModeBar": False})


def bars(df: pd.DataFrame, label: str, value: str, key: str, text: str, hover: str) -> None:
    """Horizontal bars. text and hover are format strings that use the column names."""
    rows = df.to_dict("records")
    fig = go.Figure(go.Bar(
        x=df[value], y=df[label].astype(str), orientation="h", width=0.6,
        text=[text.format(**r) for r in rows], textposition="outside", cliponaxis=False,
        textfont=dict(color=C["ink"]), marker=dict(color=C["main"], cornerradius=4),
        customdata=[hover.format(**r) for r in rows], hovertemplate="%{customdata}<extra></extra>",
    ))
    fig.update_xaxes(visible=False, range=[0, float(df[value].max() or 1) * 1.32])
    fig.update_yaxes(autorange="reversed", type="category", ticksuffix="  ",
                     showline=True, linecolor=C["axis"])
    show(fig, key, 30 * len(df) + 16)


def trend(df: pd.DataFrame, value: str, key: str, hover: str, prefix: str = "", suffix: str = "") -> None:
    """Monthly line with a vertical guide on hover."""
    fig = go.Figure(go.Scatter(
        x=df["month"], y=df[value], mode="lines+markers" if len(df) < 3 else "lines",
        line=dict(color=C["main"], width=2), marker=dict(size=8),
        customdata=[hover.format(**r) for r in df.to_dict("records")],
        hovertemplate="%{customdata}<extra></extra>",
    ))
    fig.update_layout(hovermode="x")
    fig.update_xaxes(showgrid=False, showline=True, linecolor=C["axis"], tickformat="%b %Y",
                     hoverformat="%B %Y", nticks=6, showspikes=True, spikemode="across",
                     spikethickness=1, spikedash="solid", spikecolor=C["axis"])
    fig.update_yaxes(rangemode="tozero", gridcolor=C["grid"], zeroline=False, nticks=5,
                     tickprefix=prefix, ticksuffix=suffix + " ", tickformat="~s")
    show(fig, key, 260)


def tile_map(df: pd.DataFrame, value: str, key: str, text: str, hover: str) -> None:
    """One square per Brazilian state, colored by value. States without data stay empty."""
    data = {r["state"]: r for r in df.to_dict("records")}
    low, high = df[value].min(), df[value].max()
    z, tips = [[None] * 6 for _ in range(8)], [[""] * 6 for _ in range(8)]
    fig = go.Figure()
    for state, (x, y) in TILES.items():
        row = data.get(state)
        color = C["muted"]
        if row:
            z[y][x], tips[y][x] = float(row[value]), hover.format(**row)
            level = (row[value] - low) / (high - low) if high > low else 0.5
            color = "#ffffff" if (level < 0.42 if DARK else level > 0.58) else "#0b0b0b"
        label = f"<b>{state}</b><br>{text.format(**row)}" if row else state
        fig.add_annotation(x=x, y=y, text=label, showarrow=False, font=dict(size=12, color=color))
    fig.add_trace(go.Heatmap(
        z=z, text=tips, colorscale=RAMP, xgap=3, ygap=3, showscale=False, hoverongaps=False,
        zmin=low if high > low else low - 1, zmax=high if high > low else high + 1,
        hovertemplate="%{text}<extra></extra>",
    ))
    fig.update_xaxes(visible=False, range=[-0.5, 5.5])
    fig.update_yaxes(visible=False, range=[7.5, -0.5])
    show(fig, key, 430)


def heading(title: str, note: str) -> None:
    st.subheader(title)
    st.caption(note)


def sources(*names: str) -> None:
    """The data and the SQL behind the charts of a tab."""
    with st.expander("See the data and SQL", icon=":material/database:"):
        name = st.selectbox("Query", names, format_func=lambda n: n.replace("_", " ").capitalize(),
                            key=f"query_{names[0]}")
        st.dataframe(d[name], hide_index=True, width="stretch")
        st.code(SQL[name], language="sql")


def nice(category: str) -> str:
    return category.replace("_", " ").capitalize()


# ---------- Data ----------
@st.cache_data(show_spinner=False)
def options(db_version: float):
    return q.filter_options()


@st.cache_data(show_spinner="Running the queries…", max_entries=100)
def results(years, states, categories, db_version: float, sql_version: float):
    return q.run_queries(years, states, categories)


try:
    # The file times are part of the cache key: a new ETL run or an edited query refreshes the page.
    db_version, sql_version = q.DB_FILE.stat().st_mtime, q.QUERIES_FILE.stat().st_mtime
    choices = options(db_version)
except (FileNotFoundError, duckdb.Error) as err:
    st.error(f"The warehouse is not ready. Run `python src/run.py` first.\n\n{err}")
    st.stop()
SQL = q.load_queries()

# ---------- Filters ----------
with st.sidebar:
    st.header("Filters")
    years = st.multiselect("Year", choices["year"], placeholder="All years")
    states = st.multiselect("Customer state", choices["customer_state"], placeholder="All states")
    categories = st.multiselect("Category", choices["category"], format_func=nice,
                                placeholder="All categories")
    st.caption("With a category selected, delivery, rating, customer and payment figures cover "
               "the orders that contain at least one item from it.")

d = results(tuple(years), tuple(states), tuple(categories), db_version, sql_version)

# ---------- Header ----------
st.title("Olist sales dashboard")
st.markdown("Revenue is the price of items sold, without freight. "
            "Canceled and unavailable orders are left out.")

total = d["overview"].iloc[0]
if not total["orders"]:
    st.info("No orders match these filters. Remove one to see data again.", icon=":material/filter_alt_off:")
    st.stop()
delivery, corr, repeat = (d[n].iloc[0] for n in ("delivery_overview", "delay_correlation", "repeat_rate"))


def number(value, pattern: str) -> str:
    """Format a number, or show a dash when there is nothing to measure."""
    return "–" if pd.isna(value) else pattern.format(value)


def money(value: float) -> str:
    if value >= 999_500:
        return f"R$ {value / 1e6:.1f}M"
    return f"R$ {value / 1e3:.0f}K" if value >= 10_000 else f"R$ {value:,.0f}"


rated = d["rating_by_state"]
avg_rating = (rated["avg_rating"] * rated["rated_orders"]).sum() / rated["rated_orders"].sum() if len(rated) else None
for col, label, value in zip(
    st.columns(6),
    ["Revenue", "Orders", "Average order", "Late deliveries", "Average rating", "Repeat rate"],
    [money(total["revenue"]), f"{total['orders']:,.0f}", f"R$ {total['aov']:,.0f}",
     number(delivery["late_pct"], "{:.1f}%"), number(avg_rating, "{:.2f}"),
     number(repeat["repeat_rate_pct"], "{:.1f}%")],
):
    col.metric(label, value, border=True)

tab_sales, tab_geo, tab_delivery, tab_rating, tab_customers = st.tabs(
    ["Sales", "Geography", "Deliveries", "Satisfaction", "Customers and payments"])


def full_months(df: pd.DataFrame) -> pd.DataFrame:
    """Leave out the first and last months, which hold only a few orders."""
    full = df[df["month"].between("2017-01-01", "2018-08-31")]
    return df if full.empty else full


# ---------- 1. Sales ----------
with tab_sales:
    months = full_months(d["sales_by_month"])
    months = months.assign(name=months["month"].dt.strftime("%B %Y"))
    period = "January 2017 to August 2018, without the incomplete first and last months" if len(months) < len(
        d["sales_by_month"]) else "By month of purchase"
    left, right = st.columns(2, gap="large")
    with left:
        heading("Monthly revenue", f"In R$. {period}.")
        trend(months, "revenue", "revenue", "<b>R$ {revenue:,.0f}</b><br>{orders:,} orders")
    with right:
        heading("Average order value", f"In R$ per order. {period}.")
        trend(months, "aov", "aov", "<b>R$ {aov:,.2f}</b><br>{orders:,} orders")

    share = d["category_share"]
    top = share.head(12).assign(category=lambda x: x["category"].map(nice))
    heading("Revenue by category",
            f"% of revenue. The {len(top)} largest of {len(share)} categories make up "
            f"{top['share_pct'].sum():.0f}%." if len(share) > len(top) else "% of revenue")
    bars(top, "category", "share_pct", "categories", "{share_pct:.1f}%",
         "<b>{share_pct:.1f}%</b><br>R$ {revenue:,.0f}<br>{category}")
    sources("sales_by_month", "category_share", "overview")

# ---------- 2. Geography ----------
with tab_geo:
    by_state = d["purchases_by_state"]
    left, right = st.columns(2, gap="large")
    with left:
        heading("Where orders come from", "Share of orders by customer state. Darker is more."
                if not DARK else "Share of orders by customer state. Brighter is more.")
        tile_map(by_state, "orders_pct", "map_orders", "{orders_pct:.1f}%",
                 "<b>{orders:,} orders</b><br>R$ {revenue:,.0f}<br>{state}")
    with right:
        top = by_state.head(10)
        heading("Top states by purchases", "Number of orders")
        bars(top, "state", "orders", "top_states", "{orders:,}",
             "<b>{orders:,} orders</b> ({orders_pct:.1f}%)<br>R$ {revenue:,.0f}<br>{state}")

    trade = d["in_out_state"]
    colors = {"In-state": C["main"], "Out-of-state": C["second"]}
    heading("In-state and out-of-state purchases",
            "Share of items bought from a seller in the customer's own state, or in another one")
    st.html('<div class="legend">' + "".join(
        f'<span><i style="background:{colors[r.purchase_type]}"></i>{r.purchase_type}: {r.items_pct:.0f}% '
        f'({r.items:,} items, average freight R$ {r.avg_freight:.2f})</span>'
        for r in trade.itertuples()) + "</div>")
    fig = go.Figure([go.Bar(
        x=[r.items_pct], y=[""], orientation="h", marker=dict(color=colors[r.purchase_type], cornerradius=4),
        hovertemplate=f"<b>{r.items_pct:.1f}%</b><br>{r.items:,} items<br>{r.purchase_type}<extra></extra>",
    ) for r in trade.itertuples()])
    fig.update_layout(barmode="stack")
    fig.update_traces(marker_line=dict(width=2, color=C["surface"]))
    fig.update_xaxes(visible=False, range=[0, 100])
    fig.update_yaxes(visible=False)
    show(fig, "in_out", 44)

    local = d["in_state_by_state"].query("in_state_pct > 0").head(10)
    if len(local) > 1:
        heading("States that buy most from their own sellers", "% of items bought in-state")
        bars(local, "state", "in_state_pct", "local_states", "{in_state_pct:.0f}%",
             "<b>{in_state_pct:.1f}%</b> of {items:,} items<br>{state}")
    sources("purchases_by_state", "in_out_state", "in_state_by_state")

# ---------- 3. Deliveries ----------
with tab_delivery:
    by_state = d["delivery_by_state"]
    if by_state.empty:
        st.info("No delivered orders match these filters.")
    else:
        left, right = st.columns(2, gap="large")
        with left:
            heading("Average delivery time", f"Days from purchase to delivery, by customer state. "
                                             f"Overall: {delivery['avg_days']:.1f} days.")
            tile_map(by_state, "avg_days", "map_days", "{avg_days:.0f} d",
                     "<b>{avg_days:.1f} days</b><br>{delivered_orders:,} delivered orders<br>{state}")
        with right:
            late = by_state.sort_values("late_pct", ascending=False).head(13)
            heading("Late deliveries by state",
                    f"% of delivered orders that arrived after the estimated date. Highest {len(late)}."
                    if len(by_state) > len(late) else
                    "% of delivered orders that arrived after the estimated date")
            bars(late, "state", "late_pct", "late_states", "{late_pct:.1f}%",
                 "<b>{late_pct:.1f}%</b> of {delivered_orders:,} orders<br>{state}")
        heading("Late deliveries over time", "% of delivered orders, by month of purchase")
        trend(full_months(d["late_by_month"]), "late_pct", "late_months",
              "<b>{late_pct:.1f}%</b> of {delivered_orders:,} orders", suffix="%")
    sources("delivery_by_state", "late_by_month", "delivery_overview")

# ---------- 4. Satisfaction ----------
with tab_rating:
    if d["rating_by_delay"].empty:
        st.info("No rated deliveries match these filters.")
    else:
        left, right = st.columns([3, 2], gap="large")
        with left:
            heading("Rating by arrival", "Average rating out of 5, compared with the estimated delivery date")
            bars(d["rating_by_delay"], "arrival", "avg_rating", "rating_delay", "{avg_rating:.2f}",
                 "<b>{avg_rating:.2f}</b> from {rated_orders:,} orders<br>{arrival}")
        with right:
            heading("Correlation with the rating", "From -1 to +1. Zero means no linear link.")
            a, b = st.columns(2)
            a.metric("Days of delay", number(corr["corr_delay"], "{:.2f}"))
            b.metric("Days to deliver", number(corr["corr_delivery_time"], "{:.2f}"))
            st.markdown("A negative number means that ratings fall as the days go up. Delay is counted "
                        "from the estimated date, so early orders have a negative delay.")

    MIN_RATED = 50
    cats = d["rating_by_category"].assign(category=lambda x: x["category"].map(nice))
    enough = cats[cats["rated_orders"] >= MIN_RATED]
    note = f"with at least {MIN_RATED} rated orders"
    if enough.empty:
        enough, note = cats, "with any rated order"
    tip = "<b>{avg_rating:.2f}</b> from {rated_orders:,} orders<br>{category}"
    if len(enough) > 16:
        left, right = st.columns(2, gap="large")
        with left:
            heading("Best rated categories", f"Average rating out of 5, categories {note}")
            bars(enough.head(8), "category", "avg_rating", "best", "{avg_rating:.2f}", tip)
        with right:
            heading("Worst rated categories", f"Average rating out of 5, categories {note}")
            bars(enough.tail(8).iloc[::-1], "category", "avg_rating", "worst", "{avg_rating:.2f}", tip)
    elif len(enough):
        heading("Rating by category", f"Average rating out of 5, categories {note}")
        bars(enough, "category", "avg_rating", "rating_cat", "{avg_rating:.2f}", tip)

    if len(rated):
        state_tip = "<b>{avg_rating:.2f}</b> from {rated_orders:,} orders<br>{state}"
        left, right = st.columns(2, gap="large")
        with left:
            heading("Rating by customer state", "Average rating out of 5. "
                    + ("Brighter" if DARK else "Darker") + " is better.")
            tile_map(rated, "avg_rating", "map_rating", "{avg_rating:.2f}", state_tip)
        with right:
            lowest = rated.iloc[::-1].head(13)
            heading("Lowest rated states", "Average rating out of 5")
            bars(lowest, "state", "avg_rating", "low_states", "{avg_rating:.2f}", state_tip)
    sources("rating_by_delay", "rating_by_category", "rating_by_state", "delay_correlation")

# ---------- 5. Customers and payments ----------
with tab_customers:
    heading("Returning customers", "People who bought on two or more different days, within the filters")
    a, b, c = st.columns(3)
    a.metric("Repeat purchase rate", f"{repeat['repeat_rate_pct']:.1f}%")
    b.metric("Returning customers", f"{repeat['returning_customers']:,.0f}",
             help=f"Out of {repeat['customers']:,.0f} customers")
    c.metric("Rate with same-day orders", f"{repeat['incl_same_day_pct']:.1f}%",
             help="Also counts people whose orders were all placed on the same day")

    left, right = st.columns(2, gap="large")
    pay = d["payment_methods"].assign(
        payment_type=lambda x: x["payment_type"].str.replace("_", " ").str.capitalize())
    with left:
        heading("Payment methods", "% of payments. One order can have several.")
        if len(pay):
            bars(pay, "payment_type", "payments_pct", "methods", "{payments_pct:.1f}%",
                 "<b>{payments:,} payments</b><br>R$ {value:,.0f}<br>{payment_type}")
    with right:
        heading("Credit card installments", "Number of payments by number of installments")
        inst = d["installments"]
        if inst.empty:
            st.info("No credit card payments match these filters.")
        else:
            fig = go.Figure(go.Bar(
                x=inst["installments"], y=inst["payments"], width=0.7,
                marker=dict(color=C["main"], cornerradius=4), customdata=inst["avg_value"],
                hovertemplate="<b>%{y:,} payments</b><br>R$ %{customdata:,.0f} on average"
                              "<br>%{x} installments<extra></extra>"))
            fig.update_xaxes(dtick=1 if inst["installments"].max() <= 12 else 2, tick0=1,
                             showline=True, linecolor=C["axis"], showgrid=False)
            fig.update_yaxes(gridcolor=C["grid"], zeroline=False, nticks=5, tickformat="~s", ticksuffix=" ")
            show(fig, "installments", 260)
    sources("repeat_rate", "payment_methods", "installments")
