"""Olist management dashboard. Run with: streamlit run src/app.py"""
from string import Formatter

import duckdb
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import italian
import predict
import queries as q
import text2sql as t2s

st.set_page_config(page_title="Olist sales dashboard", page_icon=":material/storefront:", layout="wide")

# ---------- Language ----------
ITALIAN = st.session_state.get("language") == "Italiano"  # set by the switch next to the title


def say(text: str, /, *args, **values) -> str:
    """The text in the selected language, with its {fields} filled in."""
    if ITALIAN:
        text = italian.TEXT.get(text, text)
    if not args and not values:
        return text
    return (italian.ItalianNumbers() if ITALIAN else Formatter()).format(text, *args, **values)


# The menus with translated options. The browser remembers a choice by the name it shows,
# so the choices are sent again with their new names when the language changes.
MENUS = ("f_category", "r_cat", "r_month", "query_")
RESTORED = st.session_state.pop("restored", ())


def keep_choices() -> None:
    st.session_state.restored = [k for k in st.session_state if str(k).startswith(MENUS)]
    for key in st.session_state.restored:
        st.session_state[key] = st.session_state[key]


def first_choice(key: str, index: int) -> int:
    """The default option of a menu, unless keep_choices has just set it (Streamlit warns about both)."""
    return 0 if key in RESTORED else index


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
    if ITALIAN:
        fig.update_layout(separators=",.")
    st.plotly_chart(fig, key=key, width="stretch", theme=None,
                    config={"displayModeBar": False, **(italian.PLOTLY if ITALIAN else {})})


def bars(df: pd.DataFrame, label: str, value: str, key: str, text: str, hover: str) -> None:
    """Horizontal bars. text and hover are format strings that use the column names."""
    rows = df.to_dict("records")
    fig = go.Figure(go.Bar(
        x=df[value], y=df[label].astype(str), orientation="h", width=0.6,
        text=[say(text, **r) for r in rows], textposition="outside", cliponaxis=False,
        textfont=dict(color=C["ink"]), marker=dict(color=C["main"], cornerradius=4),
        customdata=[say(hover, **r) for r in rows], hovertemplate="%{customdata}<extra></extra>",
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
        customdata=[say(hover, **r) for r in df.to_dict("records")],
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
            z[y][x], tips[y][x] = float(row[value]), say(hover, **row)
            level = (row[value] - low) / (high - low) if high > low else 0.5
            color = "#ffffff" if (level < 0.42 if DARK else level > 0.58) else "#0b0b0b"
        label = f"<b>{state}</b><br>{say(text, **row)}" if row else state
        fig.add_annotation(x=x, y=y, text=label, showarrow=False, font=dict(size=12, color=color))
    fig.add_trace(go.Heatmap(
        z=z, text=tips, colorscale=RAMP, xgap=3, ygap=3, showscale=False, hoverongaps=False,
        zmin=low if high > low else low - 1, zmax=high if high > low else high + 1,
        hovertemplate="%{text}<extra></extra>",
    ))
    fig.update_xaxes(visible=False, range=[-0.5, 5.5])
    fig.update_yaxes(visible=False, range=[7.5, -0.5])
    show(fig, key, 430)


def heading(title: str, note: str, /, **values) -> None:
    st.subheader(say(title))
    st.caption(say(note, **values))


def sources(*names: str) -> None:
    """The data and the SQL behind the charts of a tab."""
    with st.expander(say("See the data and SQL"), icon=":material/database:"):
        name = st.selectbox(say("Query"), names, format_func=lambda n: say(n.replace("_", " ").capitalize()),
                            key=f"query_{names[0]}")
        st.dataframe(d[name], hide_index=True, width="stretch")
        st.code(SQL[name], language="sql")


def nice(category: str) -> str:
    name = category.replace("_", " ").capitalize()
    return italian.CATEGORIES.get(category, name) if ITALIAN else name


def by_name(names: list[str]) -> list[str]:
    """Categories in the alphabetical order of the selected language."""
    return sorted(names, key=nice) if ITALIAN else names


# ---------- Data ----------
@st.cache_data(show_spinner=False)
def options(db_version: float):
    return q.filter_options()


@st.cache_data(show_spinner=say("Running the queries…"), max_entries=100)
def results(years, states, categories, db_version: float, sql_version: float):
    return q.run_queries(years, states, categories)


try:
    # The file times are part of the cache key: a new ETL run or an edited query refreshes the page.
    db_version, sql_version = q.DB_FILE.stat().st_mtime, q.QUERIES_FILE.stat().st_mtime
    choices = options(db_version)
except (FileNotFoundError, duckdb.Error) as err:
    st.error(say("The warehouse is not ready. Run `python src/run.py` first.\n\n{err}", err=err))
    st.stop()
SQL = q.load_queries()

# ---------- Filters ----------
with st.sidebar:
    st.header(say("Filters"))
    # The keys keep the selection when the language, and so the labels, change.
    years = st.multiselect(say("Year"), choices["year"], placeholder=say("All years"), key="f_year")
    states = st.multiselect(say("Customer state"), choices["customer_state"],
                            placeholder=say("All states"), key="f_state")
    categories = st.multiselect(say("Category"), by_name(choices["category"]), format_func=nice,
                                placeholder=say("All categories"), key="f_category")
    st.caption(say("With a category selected, delivery, rating, customer and payment figures cover "
                   "the orders that contain at least one item from it."))

d = results(tuple(years), tuple(states), tuple(categories), db_version, sql_version)

# ---------- Header ----------
title, switch = st.columns([4, 1], vertical_alignment="center")
title.title(say("Olist sales dashboard"))
switch.segmented_control("Language / Lingua", ["English", "Italiano"], default="English", required=True,
                         key="language", label_visibility="collapsed", on_change=keep_choices)
st.markdown(say("Revenue is the price of items sold, without freight. "
                "Canceled and unavailable orders are left out."))

total = d["overview"].iloc[0]
if not total["orders"]:
    st.info(say("No orders match these filters. Remove one to see data again."), icon=":material/filter_alt_off:")
    st.stop()
delivery, corr, repeat = (d[n].iloc[0] for n in ("delivery_overview", "delay_correlation", "repeat_rate"))


def number(value, pattern: str) -> str:
    """Format a number, or show a dash when there is nothing to measure."""
    return "–" if pd.isna(value) else say(pattern, value)


def money(value: float) -> str:
    if value >= 999_500:
        return say("R$ {:.1f}M", value / 1e6)
    return say("R$ {:.0f}K", value / 1e3) if value >= 10_000 else say("R$ {:,.0f}", value)


rated = d["rating_by_state"]
avg_rating = (rated["avg_rating"] * rated["rated_orders"]).sum() / rated["rated_orders"].sum() if len(rated) else None
for col, label, value in zip(
    st.columns(6),
    ["Revenue", "Orders", "Average order", "Late deliveries", "Average rating", "Repeat rate"],
    [money(total["revenue"]), say("{:,.0f}", total["orders"]), say("R$ {:,.0f}", total["aov"]),
     number(delivery["late_pct"], "{:.1f}%"), number(avg_rating, "{:.2f}"),
     number(repeat["repeat_rate_pct"], "{:.1f}%")],
):
    col.metric(say(label), value, border=True)

tab_sales, tab_geo, tab_delivery, tab_rating, tab_customers, tab_ai, tab_risk = st.tabs(
    [say(name) for name in ("Sales", "Geography", "Deliveries", "Satisfaction", "Customers and payments",
                            ":material/auto_awesome: AI analyst", "Delivery risk")])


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
        heading("Monthly revenue", "In R$. {period}.", period=say(period))
        trend(months, "revenue", "revenue", "<b>R$ {revenue:,.0f}</b><br>{orders:,} orders")
    with right:
        heading("Average order value", "In R$ per order. {period}.", period=say(period))
        trend(months, "aov", "aov", "<b>R$ {aov:,.2f}</b><br>{orders:,} orders")

    share = d["category_share"]
    top = share.head(12).assign(category=lambda x: x["category"].map(nice))
    heading("Revenue by category",
            "% of revenue. The {shown} largest of {total} categories make up {pct:.0f}%."
            if len(share) > len(top) else "% of revenue",
            shown=len(top), total=len(share), pct=top["share_pct"].sum())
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
        f'<span><i style="background:{colors[r.purchase_type]}"></i>'
        + say("{type}: {pct:.0f}% ({items:,} items, average freight R$ {freight:.2f})",
              type=say(r.purchase_type), pct=r.items_pct, items=r.items, freight=r.avg_freight) + "</span>"
        for r in trade.itertuples()) + "</div>")
    fig = go.Figure([go.Bar(
        x=[r.items_pct], y=[""], orientation="h", marker=dict(color=colors[r.purchase_type], cornerradius=4),
        hovertemplate=say("<b>{pct:.1f}%</b><br>{items:,} items<br>{type}", pct=r.items_pct, items=r.items,
                          type=say(r.purchase_type)) + "<extra></extra>",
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
        st.info(say("No delivered orders match these filters."))
    else:
        left, right = st.columns(2, gap="large")
        with left:
            heading("Average delivery time", "Days from purchase to delivery, by customer state. "
                                             "Overall: {days:.1f} days.", days=delivery["avg_days"])
            tile_map(by_state, "avg_days", "map_days", "{avg_days:.0f} d",
                     "<b>{avg_days:.1f} days</b><br>{delivered_orders:,} delivered orders<br>{state}")
        with right:
            late = by_state.sort_values("late_pct", ascending=False).head(13)
            heading("Late deliveries by state",
                    "% of delivered orders that arrived after the estimated date. Highest {shown}."
                    if len(by_state) > len(late) else
                    "% of delivered orders that arrived after the estimated date", shown=len(late))
            bars(late, "state", "late_pct", "late_states", "{late_pct:.1f}%",
                 "<b>{late_pct:.1f}%</b> of {delivered_orders:,} orders<br>{state}")
        heading("Late deliveries over time", "% of delivered orders, by month of purchase")
        trend(full_months(d["late_by_month"]), "late_pct", "late_months",
              "<b>{late_pct:.1f}%</b> of {delivered_orders:,} orders", suffix="%")
    sources("delivery_by_state", "late_by_month", "delivery_overview")

# ---------- 4. Satisfaction ----------
with tab_rating:
    if d["rating_by_delay"].empty:
        st.info(say("No rated deliveries match these filters."))
    else:
        left, right = st.columns([3, 2], gap="large")
        with left:
            heading("Rating by arrival", "Average rating out of 5, compared with the estimated delivery date")
            by_arrival = d["rating_by_delay"].assign(arrival=lambda x: x["arrival"].map(say))
            bars(by_arrival, "arrival", "avg_rating", "rating_delay", "{avg_rating:.2f}",
                 "<b>{avg_rating:.2f}</b> from {rated_orders:,} orders<br>{arrival}")
        with right:
            heading("Correlation with the rating", "From -1 to +1. Zero means no linear link.")
            a, b = st.columns(2)
            a.metric(say("Days of delay"), number(corr["corr_delay"], "{:.2f}"))
            b.metric(say("Days to deliver"), number(corr["corr_delivery_time"], "{:.2f}"))
            st.markdown(say("A negative number means that ratings fall as the days go up. Delay is counted "
                            "from the estimated date, so early orders have a negative delay."))

    MIN_RATED = 50
    cats = d["rating_by_category"].assign(category=lambda x: x["category"].map(nice))
    enough = cats[cats["rated_orders"] >= MIN_RATED]
    note = say("with at least {shown} rated orders", shown=MIN_RATED)
    if enough.empty:
        enough, note = cats, say("with any rated order")
    tip = "<b>{avg_rating:.2f}</b> from {rated_orders:,} orders<br>{category}"
    if len(enough) > 16:
        left, right = st.columns(2, gap="large")
        with left:
            heading("Best rated categories", "Average rating out of 5, categories {note}", note=note)
            bars(enough.head(8), "category", "avg_rating", "best", "{avg_rating:.2f}", tip)
        with right:
            heading("Worst rated categories", "Average rating out of 5, categories {note}", note=note)
            bars(enough.tail(8).iloc[::-1], "category", "avg_rating", "worst", "{avg_rating:.2f}", tip)
    elif len(enough):
        heading("Rating by category", "Average rating out of 5, categories {note}", note=note)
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
    a.metric(say("Repeat purchase rate"), say("{:.1f}%", repeat["repeat_rate_pct"]))
    b.metric(say("Returning customers"), say("{:,.0f}", repeat["returning_customers"]),
             help=say("Out of {customers:,.0f} customers", customers=repeat["customers"]))
    c.metric(say("Rate with same-day orders"), say("{:.1f}%", repeat["incl_same_day_pct"]),
             help=say("Also counts people whose orders were all placed on the same day"))

    left, right = st.columns(2, gap="large")
    pay = d["payment_methods"].assign(
        payment_type=lambda x: x["payment_type"].str.replace("_", " ").str.capitalize().map(say))
    with left:
        heading("Payment methods", "% of payments. One order can have several.")
        if len(pay):
            bars(pay, "payment_type", "payments_pct", "methods", "{payments_pct:.1f}%",
                 "<b>{payments:,} payments</b><br>R$ {value:,.0f}<br>{payment_type}")
    with right:
        heading("Credit card installments", "Number of payments by number of installments")
        inst = d["installments"]
        if inst.empty:
            st.info(say("No credit card payments match these filters."))
        else:
            fig = go.Figure(go.Bar(
                x=inst["installments"], y=inst["payments"], width=0.7,
                marker=dict(color=C["main"], cornerradius=4), customdata=inst["avg_value"],
                hovertemplate=say("<b>%{y:,} payments</b><br>R$ %{customdata:,.0f} on average"
                                  "<br>%{x} installments<extra></extra>")))
            fig.update_xaxes(dtick=1 if inst["installments"].max() <= 12 else 2, tick0=1,
                             showline=True, linecolor=C["axis"], showgrid=False)
            fig.update_yaxes(gridcolor=C["grid"], zeroline=False, nticks=5, tickformat="~s", ticksuffix=" ")
            show(fig, "installments", 260)
    sources("repeat_rate", "payment_methods", "installments")

# ---------- 6. AI analyst: the model writes the SQL ----------
def index_of(options: list, value) -> int:
    return options.index(value) if value in options else 0


def auto_chart(df: pd.DataFrame, key: str) -> None:
    """A line for months and bars for groups, when the result is a list of names with a number."""
    dates = [c for c in df if len(df) and hasattr(df[c].iloc[0], "strftime")]
    numbers = [c for c in df if pd.api.types.is_numeric_dtype(df[c]) and c != "year"]
    names = [c for c in df if c not in numbers and c not in dates]
    if not names and not dates and len(numbers) > 1 and df[numbers[0]].is_unique:
        names = [numbers.pop(0)]  # such as the number of installments, or the stars of a review
    if not 2 <= len(df) <= 40 or not numbers or len(dates) + len(names) == 0:
        return
    value = numbers[0]
    data = df.dropna(subset=[value])
    if data.empty or data[value].min() < 0:
        return
    pattern = "{value:,.0f}" if (data[value] % 1 == 0).all() else "{value:,.2f}"
    if dates and not names:
        trend(pd.DataFrame({"month": pd.to_datetime(data[dates[0]]), "value": data[value]}).sort_values("month"),
              "value", key, f"<b>{pattern}</b>")
    elif names and not dates and len(data) <= 30:
        label = data[names].apply(lambda row: " · ".join(
            nice(v) if c == "category" and isinstance(v, str) else str(v)[:8] if c.endswith("_id") else str(v)
            for c, v in row.items()), axis=1)
        if label.is_unique and label.str.len().max() <= 60:
            bars(pd.DataFrame({"label": label, "value": data[value]}), "label", "value", key,
                 pattern, f"<b>{pattern}</b><br>{{label}}")
    else:
        return
    st.caption(value.replace("_", " ").capitalize())


def show_attempts(result: t2s.Result) -> None:
    if result.failed:
        with st.expander(say("Queries that did not work: {n}", n=len(result.failed)), icon=":material/build:"):
            for sql, reason in result.failed:
                st.code(sql, language="sql")
                st.caption(reason)


def show_answer(result: t2s.Result, new: bool) -> None:
    """The answer, the chart, the rows and the query. A new answer is written while the rest is already visible."""
    st.markdown(f"#### {result.question}")
    if result.clarification:
        st.info(result.clarification, icon=":material/help:")
    elif result.rows is None:
        st.error(say("The model did not find a working query in {n} attempts. Try to ask in another way.",
                     n=len(result.failed)))
    elif result.rows.empty:
        st.info(say("The query found no data."), icon=":material/search_off:")
    else:
        answer = st.empty()
        no_answer = say("The summary of the model did not match the result, so it is hidden. "
                        "The figures below come straight from the warehouse.")
        if not new:
            answer.markdown(result.answer.replace("$", r"\$") or no_answer)
        auto_chart(result.rows, "ai_chart")
        st.dataframe(result.rows.rename(columns=lambda c: c.replace("_", " ").capitalize()),
                     hide_index=True, width="stretch", height="auto" if len(result.rows) <= 10 else 320)
        if len(result.rows) >= t2s.MAX_ROWS:
            st.caption(say("Only the first {n} rows are shown.", n=t2s.MAX_ROWS))
    if result.sql:
        st.markdown(say("**The query written by the model**"))
        st.code(result.sql, language="sql")
    show_attempts(result)
    with st.expander(say("See what the model reads"), icon=":material/description:"):
        st.code(result.prompt, language=None, wrap_lines=True, height=400)
    st.caption(say("Written by {model} in {seconds:.0f} seconds. The model can misread a question: "
                   "check that the query really asks what you meant.", model=result.model, seconds=result.seconds))
    if new and result.rows is not None and len(result.rows):
        # Each write replaces the previous one. Never put a spinner or a container in this placeholder:
        # replacing it while the spinner is still inside crashes the page in the browser.
        answer.caption(say("The model is reading the result…"))
        text = ""
        for piece in t2s.explain(result):
            text += piece
            answer.markdown(text.replace("$", r"\$"))  # "$" would start a formula
        if not result.answer:
            answer.markdown(no_answer)


with tab_ai:
    heading("Ask the data",
            "Write a question in English or Italian. A language model running on this computer turns it into SQL, "
            "the warehouse runs the query, and the model explains the result. Nothing leaves the computer. "
            "The filters do not apply here: name the year, state or category in the question.")
    models = t2s.installed_models()
    if models is None:
        st.warning(say("Ollama is not running. Install it from ollama.com and start it, "
                       "then run `ollama pull {model}` in a terminal.", model=t2s.DEFAULT_MODEL),
                   icon=":material/power_off:")
    elif not models:
        st.warning(say("Ollama has no model yet. Run `ollama pull {model}` in a terminal, "
                       "then reload this page.", model=t2s.DEFAULT_MODEL), icon=":material/download:")
    elif not t2s.ready():
        st.warning(say("The warehouse was built with an older version of the project. "
                       "Run `python src/etl.py`, then reload this page."), icon=":material/update:")
    else:
        asked = None
        with st.form("ai_question", border=False):
            left, right = st.columns([4, 1], vertical_alignment="bottom")
            text = left.text_input(say("Your question"), key="ai_text",
                                   placeholder=say("For example: how many orders did we receive in May 2018?"))
            if right.form_submit_button(say("Ask"), key="ai_ask", icon=":material/send:",
                                        width="stretch") and text.strip():
                asked = text.strip()
        ideas = ["Which 5 states have the highest revenue?",
                 "Show the number of orders per month in 2018",
                 "Which 10 categories have the highest percentage of late deliveries?",
                 "What is the average rating of late and on-time orders?",
                 "Which are the 5 best-selling categories in Bahia?",
                 "How many customers bought only once?"]
        for i, column in enumerate(st.columns(3) + st.columns(3)):
            if column.button(say(ideas[i]), key=f"ai_idea_{i}", width="stretch"):
                asked = say(ideas[i])
        model = st.selectbox(say("Model"), models, index_of(models, t2s.DEFAULT_MODEL), key="ai_model")

        if asked:
            st.session_state.pop("ai_result", None)
            try:
                with st.spinner(say("The model is writing the query. The first question takes about a minute, "
                                    "because the model has to read the description of the data…")):
                    result = t2s.ask(model, asked)
                st.session_state.ai_result = result
                show_answer(result, new=True)
            except Exception as err:  # the model stopped or Ollama closed
                st.error(say("The model did not answer: {err}", err=err))
        elif "ai_result" in st.session_state:
            show_answer(st.session_state.ai_result, new=False)

# ---------- 7. Delivery risk ----------
@st.cache_resource(show_spinner=say("Training the model…"))
def late_model(db_version: float) -> predict.LateModel:
    return predict.train()


def month_name(month: int) -> str:
    return italian.MONTHS[month - 1].capitalize() if ITALIAN else pd.Timestamp(2018, month, 1).strftime("%B")


with tab_risk:
    lm = late_model(db_version)
    heading("Will this order arrive late?",
            "A model that scores each new order with the information known at checkout. It was "
            "trained on orders bought before April 2018 and tested on the "
            "{orders:,} delivered after. Not affected by the filters.", orders=lm.test_orders)
    a, b, c = st.columns(3)
    a.metric(say("Late orders caught in the riskiest 10%"), say("{:.0%}", lm.top10_capture),
             help=say("A random 10% of orders would hold 10% of the late ones"))
    b.metric(say("Late rate in the riskiest 10%"), say("{:.1%}", lm.top10_rate),
             help=say("Against {rate:.1%} for all orders in the test period", rate=lm.base_rate))
    c.metric(say("AUC"), say("{:.2f}", lm.auc), help=say("0.5 means guessing, 1.0 means perfect"))

    left, right = st.columns(2, gap="large")
    with left, st.container(border=True):
        st.markdown(say("**Try an order**"))
        o = lm.options
        x1, x2 = st.columns(2)
        order = dict(
            customer_state=x1.selectbox(say("Customer state"), o["customer_state"],
                                        index_of(o["customer_state"], "RJ"), key="r_cs"),
            seller_state=x2.selectbox(say("Seller state"), o["seller_state"],
                                      index_of(o["seller_state"], "SP"), key="r_ss"),
            category=st.selectbox(say("Category"), by_name(o["category"]),
                                  first_choice("r_cat", index_of(by_name(o["category"]), "bed_bath_table")),
                                  format_func=nice, key="r_cat"),
            promised_days=st.slider(say("Days promised to the customer"), 3, 60, 24, key="r_days"),
        )
        x1, x2, x3 = st.columns(3)
        order["price"] = float(x1.number_input(say("Order value (R$)"), 1, 10_000, 120, step=10, key="r_price"))
        order["freight"] = float(x2.number_input(say("Freight (R$)"), 0, 500, 20, step=5, key="r_freight"))
        order["weight_g"] = x3.number_input(say("Weight (g)"), 0, 50_000, 1_500, step=250, key="r_weight")
        x1, x2, x3 = st.columns(3)
        order["purchase_month"] = x1.selectbox(say("Month of purchase"), range(1, 13), first_choice("r_month", 10),
                                               format_func=month_name,
                                               key="r_month")
        order["items"] = x2.number_input(say("Items"), 1, 20, 1, key="r_items")
        order["sellers"] = x3.number_input(say("Sellers"), 1, 5, 1, key="r_sellers")
    with right:
        risk = predict.late_risk(lm, order)
        times = risk / lm.overall_rate
        verdict = ("Lower risk than average" if times < 1 else
                   "Higher risk than average" if times < 2 else "High risk: worth acting on")
        st.metric(say("Chance of arriving late"), say("{:.0%}", risk), border=True)
        st.markdown(say("**{verdict}.** That is {times:.1f} times the average order ({rate:.1%}).",
                        verdict=say(verdict), times=times, rate=lm.overall_rate))
        st.caption(say("Ways to act on a high score: promise a later date, choose a seller nearer the "
                       "customer, or ship this order first."))
        imp = lm.importance.clip(lower=0)
        imp = (100 * imp / imp.sum()).sort_values(ascending=False).head(6).rename("pct").reset_index()
        imp["index"] = imp["index"].map(say)
        heading("What the model relies on", "Share of the model's accuracy that comes from each factor")
        bars(imp, "index", "pct", "risk_importance", "{pct:.0f}%", "<b>{pct:.1f}%</b><br>{index}")
