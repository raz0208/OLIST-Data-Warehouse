"""AI analyst: collect aggregated data from the warehouse and ask a local LLM through Ollama.

The model never sees raw tables. It gets a few small summaries (state or category against
Brazil as a whole) and, for review questions, a sample of negative reviews.
"""
import calendar
import re
import unicodedata
from typing import Iterator

import ollama
import pandas as pd

from italian import CATEGORIES, MONTHS

DEFAULT_MODEL = "qwen2.5:3b"
MAX_REVIEWS = 20      # negative reviews sent to the model
MIN_ORDERS = 20       # smallest group shown in a breakdown

STATE_NAMES = {
    "AC": "Acre", "AL": "Alagoas", "AP": "Amapá", "AM": "Amazonas", "BA": "Bahia", "CE": "Ceará",
    "DF": "Distrito Federal", "ES": "Espírito Santo", "GO": "Goiás", "MA": "Maranhão",
    "MT": "Mato Grosso", "MS": "Mato Grosso do Sul", "MG": "Minas Gerais", "PA": "Pará",
    "PB": "Paraíba", "PR": "Paraná", "PE": "Pernambuco", "PI": "Piauí", "RJ": "Rio de Janeiro",
    "RN": "Rio Grande do Norte", "RS": "Rio Grande do Sul", "RO": "Rondônia", "RR": "Roraima",
    "SC": "Santa Catarina", "SP": "São Paulo", "SE": "Sergipe", "TO": "Tocantins",
}

SYSTEM_PROMPT = """You are a senior e-commerce analyst at Olist, a Brazilian online marketplace.
You answer business managers with figures from the company's data warehouse.

Rules:
- Answer the question that was asked, using only the data you are given. Copy its numbers exactly.
- If the data does not contain the answer, say so. Never guess, and never answer about something else instead.
- Ratings go from 1 to 5. "Negative" means a rating of 1 or 2. "Late" means delivered after the estimated date.
- Amounts are in Brazilian reais (R$).
- Customer reviews are written in Portuguese. Never invent a quote, and always translate the ones you use."""

REVIEW_SECTION = "**What customers say**"

# Readable names for the columns. Any other name only loses its underscores.
LABELS = {
    "avg_rating": "Average rating", "negative_reviews_pct": "Negative reviews (%)",
    "late_pct": "Late deliveries (%)", "late_deliveries_pct": "Late deliveries (%)",
    "delivery_days": "Average delivery time (days)", "avg_delivery_days": "Average delivery time (days)",
    "avg_promised_days": "Promised delivery time (days)", "not_delivered_pct": "Orders not delivered (%)",
    "avg_price": "Average price (R$)", "avg_freight": "Average freight (R$)",
    "freight_as_pct_of_price": "Freight as % of price", "pct_of_negative": "Share of negative reviews (%)",
    "items_from_local_sellers_pct": "Items from sellers in the same state (%)",
    "pct_of_items": "Share of items (%)", "revenue_brl": "Revenue (R$)", "home_confort": "Home comfort",
}


def readable(text: str) -> str:
    """Replace database names with plain words, so the model cannot repeat them: avg_rating -> Average rating"""
    return re.sub(r"\b[a-z]+(?:_[a-z0-9]+)+\b",
                  lambda m: LABELS.get(m[0], m[0].replace("_", " ").capitalize()), text)


# ---------- Context: small tables from the warehouse ----------
def lines(df: pd.DataFrame) -> str:
    """One line per row, with the name next to each value: small models mix up the columns of a table."""
    def value(v):
        if pd.isna(v):
            return "no data"
        return f"{v:,.2f}" if isinstance(v, float) else f"{v:,}" if isinstance(v, int) else str(v)
    return "\n".join("- " + "; ".join(f"{k}: {value(v)}" for k, v in row.items())
                     for row in df.to_dict("records")) or "(no data)"


def table(con, title: str, sql: str, params=()) -> str:
    return f"### {title}\n{lines(con.execute(sql, list(params)).df())}"


def order_profile(con, rows: list[tuple[str, str, list]]) -> pd.DataFrame:
    """One line per group: rating, negative share and delivery figures. rows = (label, where, params)"""
    parts, params = [], []
    for label, where, p in rows:
        parts.append(f"""
            SELECT '{label}' AS scope, count(*) AS orders,
                   avg(review_score) AS avg_rating,
                   100 * avg((review_score <= 2)::INT) AS negative_reviews_pct,
                   100 * avg(is_late) AS late_deliveries_pct,
                   avg(delivery_days) AS avg_delivery_days,
                   avg(delivery_days - delay_days) AS avg_promised_days,
                   100 * avg((delivery_days IS NULL)::INT) AS not_delivered_pct
            FROM v_orders WHERE {where}""")
        params += p
    return con.execute(" UNION ALL ".join(parts), params).df()


def item_profile(con, rows: list[tuple[str, str, list]]) -> pd.DataFrame:
    """One line per group: prices, freight and share bought from sellers in the same state."""
    parts, params = [], []
    for label, where, p in rows:
        parts.append(f"""
            SELECT '{label}' AS scope, count(*) AS items, avg(price) AS avg_price,
                   avg(freight_value) AS avg_freight,
                   100 * sum(freight_value) / sum(price) AS freight_as_pct_of_price,
                   100 * avg((customer_state = seller_state)::INT) AS items_from_local_sellers_pct
            FROM v_items WHERE {where}""")
        params += p
    return con.execute(" UNION ALL ".join(parts), params).df()


def comparison(con, label: str, order_where: str, item_where: str, params: list) -> str:
    """Orders and items of one group next to Brazil, with the largest gaps spelled out.
    Small models read a ready-made list of differences better than they compare tables."""
    orders = order_profile(con, [(label, order_where, params), ALL])
    items = item_profile(con, [(label, item_where, params), ALL])
    gaps = []
    for df in (orders, items):
        for col in df.columns[2:]:
            mine, brazil = df[col]
            if pd.notna(mine) and pd.notna(brazil) and brazil:
                gaps.append((abs(mine / brazil - 1), f"- {col}: {mine:,.2f} vs {brazil:,.2f} in Brazil "
                                                     f"({mine / brazil - 1:+.0%})"))
    top = "\n".join(line for _, line in sorted(gaps, reverse=True)[:5])
    if orders["orders"].iloc[0] < 100:
        top = (f"- WARNING: only {orders['orders'].iloc[0]} orders, too few for firm conclusions. "
               "Say so in the answer.\n" + top)
    return (f"### Largest differences from Brazil\n{top}\n\n"
            f"### Orders compared with Brazil\n{lines(orders)}\n\n"
            f"### Items compared with Brazil\n{lines(items)}")


def negative_by_delivery(con, where: str, params: list) -> str:
    return table(con, "Negative reviews (1-2 stars) by delivery outcome", f"""
        SELECT delivery, count(*) AS negative_reviews,
               100.0 * count(*) / sum(count(*)) OVER () AS pct_of_negative
        FROM v_reviews WHERE review_score <= 2 AND {where}
        GROUP BY delivery ORDER BY negative_reviews DESC""", params)


def review_sample(con, where: str, params: list) -> str:
    """Negative reviews with a comment. The order is random but the same on every run."""
    df = con.execute(f"""
        SELECT delivery, review_score,
               concat_ws(': ', comment_title, comment_message) AS text
        FROM v_reviews
        WHERE review_score <= 2 AND comment_message IS NOT NULL AND {where}
        ORDER BY hash(review_id) LIMIT {MAX_REVIEWS}""", params).df()
    if df.empty:
        return "### Sample of negative reviews\n(no reviews with a comment)"
    lines = [f"- [{r.delivery}, {r.review_score} stars] {' '.join(r.text.split())[:220]}"
             for r in df.itertuples()]
    return f"### Sample of {len(lines)} negative reviews (Portuguese)\n" + "\n".join(lines)


ALL = ("Brazil", "TRUE", [])


def state_ratings(con, state: str) -> str:
    return "\n\n".join([
        comparison(con, state, "customer_state = ?", "customer_state = ?", [state]),
        negative_by_delivery(con, "customer_state = ?", [state]),
        table(con, f"Lowest rated categories in {state} (at least {MIN_ORDERS} rated orders)", f"""
            SELECT category, count(*) AS rated_orders, avg(review_score) AS avg_rating,
                   100 * avg(is_late) AS late_pct
            FROM (SELECT DISTINCT i.order_id, i.category, o.review_score, o.is_late
                  FROM v_items i JOIN v_orders o USING (order_id)
                  WHERE i.customer_state = ? AND o.review_score IS NOT NULL)
            GROUP BY category HAVING count(*) >= {MIN_ORDERS}
            ORDER BY avg_rating LIMIT 5""", [state]),
        seller_states(con, state),
        review_sample(con, "customer_state = ?", [state]),
    ])


def seller_states(con, state: str) -> str:
    return table(con, f"Where the items bought in {state} come from (seller state)", """
        SELECT i.seller_state, count(*) AS items,
               100.0 * count(*) / sum(count(*)) OVER () AS pct_of_items,
               100 * avg(o.is_late) AS late_pct, avg(o.delivery_days) AS delivery_days,
               avg(o.review_score) AS avg_rating
        FROM v_items i JOIN v_orders o USING (order_id)
        WHERE i.customer_state = ?
        GROUP BY i.seller_state ORDER BY items DESC LIMIT 5""", [state])


def late_deliveries(con, state: str) -> str:
    return "\n\n".join([
        comparison(con, state, "customer_state = ?", "customer_state = ?", [state]),
        seller_states(con, state),
        table(con, f"Categories with most late deliveries in {state} (at least {MIN_ORDERS} delivered orders)", f"""
            SELECT category, count(*) AS delivered_orders, 100 * avg(is_late) AS late_pct,
                   avg(delivery_days) AS delivery_days
            FROM (SELECT DISTINCT i.order_id, i.category, o.is_late, o.delivery_days
                  FROM v_items i JOIN v_orders o USING (order_id)
                  WHERE i.customer_state = ? AND o.is_late IS NOT NULL)
            GROUP BY category HAVING count(*) >= {MIN_ORDERS}
            ORDER BY late_pct DESC LIMIT 5""", [state]),
        table(con, f"Late deliveries in {state} by month of purchase", """
            SELECT strftime(month, '%Y-%m') AS month, count(*) AS delivered_orders,
                   100 * avg(is_late) AS late_pct
            FROM v_orders WHERE customer_state = ? AND is_late IS NOT NULL
            GROUP BY month HAVING count(*) >= 10 ORDER BY month""", [state]),
    ])


def category_reviews(con, category: str) -> str:
    in_cat = "order_id IN (SELECT order_id FROM v_items WHERE category = ?)"
    return "\n\n".join([
        comparison(con, category, in_cat, "category = ?", [category]),
        negative_by_delivery(con, in_cat, [category]),
        table(con, f"Sellers with most negative reviews in {category} (at least 10 rated orders)", """
            SELECT left(seller_id, 8) AS seller, count(*) AS rated_orders,
                   count(*) FILTER (WHERE review_score <= 2) AS negative_reviews,
                   avg(review_score) AS avg_rating, 100 * avg(is_late) AS late_pct
            FROM (SELECT DISTINCT i.order_id, i.seller_id, o.review_score, o.is_late
                  FROM v_items i JOIN v_orders o USING (order_id)
                  WHERE i.category = ? AND o.review_score IS NOT NULL)
            GROUP BY seller_id HAVING count(*) >= 10
            ORDER BY negative_reviews DESC, seller LIMIT 5""", [category]),
        review_sample(con, in_cat, [category]),
    ])


def overview(con) -> str:
    """General figures, for questions that ask for advice."""
    return "\n\n".join([
        table(con, "Headline figures", """
            SELECT (SELECT sum(price) FROM v_items) AS revenue_brl,
                   count(*) AS orders, avg(review_score) AS avg_rating,
                   100 * avg(is_late) AS late_pct, avg(delivery_days) AS delivery_days
            FROM v_orders"""),
        table(con, "States with most late deliveries (at least 300 orders)", """
            SELECT customer_state AS state, count(*) AS orders, avg(review_score) AS avg_rating,
                   100 * avg(is_late) AS late_pct, avg(delivery_days) AS delivery_days
            FROM v_orders GROUP BY 1 HAVING count(*) >= 300 ORDER BY late_pct DESC LIMIT 8"""),
        table(con, "Top 8 categories by revenue", """
            SELECT category, sum(price) AS revenue_brl, count(DISTINCT order_id) AS orders,
                   avg(review_score) AS avg_rating
            FROM v_items GROUP BY 1 ORDER BY revenue_brl DESC LIMIT 8"""),
        table(con, "Lowest rated product categories (at least 200 rated orders)", """
            SELECT category, count(*) AS rated_orders, avg(review_score) AS avg_rating,
                   100 * avg((review_score <= 2)::INT) AS negative_reviews_pct,
                   count(*) FILTER (WHERE review_score <= 2) AS negative_reviews,
                   100 * avg(is_late) AS late_deliveries_pct
            FROM (SELECT DISTINCT i.order_id, i.category, o.review_score, o.is_late
                  FROM v_items i JOIN v_orders o USING (order_id)
                  WHERE o.review_score IS NOT NULL)
            GROUP BY 1 HAVING count(*) >= 200 ORDER BY avg_rating LIMIT 8"""),
    ])


def plain(text: str) -> str:
    """Lowercase, without accents: 'São Paulo' -> 'sao paulo'"""
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()


def named_states(question: str) -> list[str]:
    """The states named in a question, by code (SP) or by name (São Paulo)."""
    words = plain(question)
    found = [code for code in STATE_NAMES if re.search(rf"\b{code}\b", question)]
    # Longest names first, so "mato grosso do sul" is not also "mato grosso". "para" alone
    # is too common a word to count as Pará.
    for code, name in sorted(STATE_NAMES.items(), key=lambda kv: -len(kv[1])):
        if code != "PA" and re.search(rf"\b{plain(name)}\b", words):
            words = words.replace(plain(name), " ")
            found.append(code)
    return list(dict.fromkeys(found))


def find_topics(question: str, categories: list[str]) -> tuple[str | None, str | None]:
    """The first state and category named in a question, if any. Categories also by their Italian name."""
    words = plain(question)
    names = [(c.replace("_", " "), c) for c in categories]
    names += [(plain(CATEGORIES[c]), c) for c in categories if c in CATEGORIES]
    words_only = words.replace("_", " ")
    category = next((c for name, c in sorted(names, key=lambda n: -len(n[0]))
                     if re.search(rf"\b{re.escape(name)}\b", words_only)), None)
    return next(iter(named_states(question)), None), category


# ---------- Typed questions: find the topic, then collect only the figures about it ----------
# The words are matched on plain(question): lowercase, without accents, in English and Italian.
SALE = "FILTER (WHERE sale AND items > 0)"  # the same orders as the rest of the dashboard

# Figures: name -> (label, SQL on one row per order, words). The first one found decides the ranking.
METRICS = {
    "canceled": ("Canceled or unavailable orders", "count(*) FILTER (WHERE NOT sale)",
                 r"cancel|unavailable|annullat|cancellat|non disponibil"),
    "late": ("Late deliveries (%)", f"100 * avg(is_late) {SALE}", r"\blate\b|delay|on time|ritard|puntual"),
    "days": ("Average delivery time (days)", f"avg(delivery_days) {SALE}",
             r"deliver(y|ies)\b|shipping time|how long|fast|slow|consegn[ae]\b|quanto tempo|veloc|lent[aeio]\b"),
    "rating": ("Average rating", f"avg(rating) {SALE}",
               r"rating|\brated\b|review|satisf|\bstars?\b|score|happy|"
               r"valutaz|recension|soddisf|stell[ae]|\bvot[oi]\b"),
    "freight": ("Average freight per item (R$)", f"sum(freight) {SALE} / sum(items) {SALE}",
                r"freight|shipping(?! time)|spedizion"),
    "aov": ("Average order value (R$)", f"sum(revenue) {SALE} / count(*) {SALE}",
            r"average order|order value|\baov\b|basket|ordine medio|valore medio|spesa media"),
    "price": ("Average price per item (R$)", f"sum(revenue) {SALE} / sum(items) {SALE}",
              r"\bprices?\b|expensive|cheap|prezz|costos|economic"),
    "revenue": ("Revenue (R$)", f"sum(revenue) {SALE}",
                r"revenue|turnover|\bsales\b|income|earn|fatturat|ricav|incass|vendite|guadagn"),
    "customers": ("Customers", f"count(DISTINCT customer) {SALE}",
                  r"(how many|number of|most|unique|new|loyal|returning|repeat) (customer|client|buyer)|repeat|loyal|"
                  r"returning|(quanti|numero di|piu|nuovi) clienti|fedel|riacquist"),
    "units": ("Units sold", f"sum(items) {SALE}",
              r"\bitems?\b|\bunits?\b|\bsold\b|best.?selling|articol|\bunita\b|pezzi|vendut"),
    "orders": ("Orders", f"count(*) {SALE}", r"\borders?\b|purchas|bought|\bordin[ei]\b|acquist|comprat"),
}
AVERAGES = ("late", "days", "rating", "freight", "aov", "price")  # need enough orders to be fair

# Ways to split the figures: name -> (label, SQL on the table "sel", smallest group for averages, words)
SPLITS = {
    "category": ("Category", "category", 50, r"categor"),
    "product": ("Product", "left(product_id, 8) || ' (' || category || ')'", 50,
                r"\bproducts?\b|best.?selling|\bprodott[oi]\b"),
    "seller": ("Seller", "left(seller_id, 8) || ' (' || seller_state || ')'", 50,
               r"\bsellers?\b|vendor|merchant|venditor"),
    "state": ("Customer state", "state", 0,
              r"\bstates?\b|region|\bwhere\b|(qual[ei]|per|nello|negli|ogni|lo|gli|degli|dello) stat[oi]\b|\bdove\b"),
    "city": ("City", "city || ' (' || state || ')'", 50, r"\bcit(y|ies)\b|\bcitta\b"),
    "weekday": ("Day of the week", "weekday", 0,
                r"weekday|day of the week|(which|what) day|giorno della settimana|che giorno"),
    "year": ("Year", "year", 0, r"\byears?\b|yearly|annual|\bann[oi]\b"),
    "month": ("Month", "month", 100, r"\bmonths?\b|monthly|season|peak|trend|over time|\bwhen\b|grow|christmas|"
                                     r"black friday|\bmes[ei]\b|mensil|stagion|andament|\bquando\b|crescit|natal"),
}
STATUS_WORDS = (r"cancel|unavailable|status|shipped|processing|invoiced|(were|was|been|not|are) delivered|undelivered|"
                r"annullat|cancellat|non disponibil|stato d|consegnat[io]\b|spedit[io]\b")
PAYMENT_WORDS = (r"\bpa(y|id)|boleto|\bcards?\b|installment|voucher|\bdebit|\bcredit|pagament|pagat|pagan|"
                 r"\bcarta\b|\brate\b(?= |$)(?!.*(rating|deliver))|\bbuon[oi]\b")
COMPLAINT_WORDS = r"complain|customers? say|comments?\b|lament|dicono|comment[oi]\b"
ADVICE_WORDS = (r"\bwhy\b|should|recommend|suggest|advice|improve|reduce|"
                r"how (can|could|do|to) (we )?(increase|grow|fix)|"
                r"perche|dovre|dovremmo|consigli|suggeri|miglior(are|iamo)|ridurre|come (possiamo|si puo)")
LOWEST = r"lowest|least|fewest|minimum|smallest|cheapest|fastest|piu bass|\bmeno\b|minor|piu economic|piu veloc"
MOST = r"\bmost\b|highest|\btop\b|peak|\bpiu\b|maggior|massim"
WORST, BEST = r"\bworst\b|peggior", r"\bbest\b(?!.?sell)|miglior[ei]?\b"
MONTH_NAMES = [name.lower() for name in calendar.month_name[1:]]
NO_DATA = "(The data has no figures about this question.)"


def select_orders(con, state: str | None, category: str | None, by_seller: bool, years: list[str],
                  month: int | None) -> None:
    """Fill the temporary table "sel": one row per item of the selected orders, canceled ones included.
    Orders without items exist only among the payments, and get one row without a product."""
    where, params = ["d.year IN (SELECT DISTINCT year FROM v_orders)"], []
    for condition, value in ((("l.seller_state" if by_seller else "c.state") + " = ?", state),
                             ("l.category = ?", category), ("d.month = ?", month)):
        if value:
            where.append(condition)
            params.append(value)
    if years:
        where.append(f"d.year IN ({', '.join(years)})")
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE sel AS
        WITH l AS (
            SELECT f.order_id, f.customer_key, f.purchase_date_key, f.order_status, f.price, f.freight_value,
                   f.delivery_days, f.is_late, f.review_score, p.product_id, p.category_en AS category,
                   s.seller_id, s.state AS seller_state, 1 AS item
            FROM main.fact_order_items f
            JOIN main.dim_products p USING (product_key) JOIN main.dim_sellers s USING (seller_key)
            UNION ALL
            SELECT DISTINCT order_id, customer_key, purchase_date_key, order_status, NULL, NULL,
                   NULL, NULL, NULL, NULL, NULL, NULL, NULL, 0
            FROM main.fact_payments
            WHERE order_id NOT IN (SELECT order_id FROM main.fact_order_items))
        SELECT l.*, c.customer_unique_id AS customer, c.state, c.city, d.year,
               strftime(d.date, '%Y-%m') AS month, strftime(d.date, '%A') AS weekday,
               l.order_status NOT IN ('canceled', 'unavailable') AS sale
        FROM l JOIN main.dim_customers c USING (customer_key)
        JOIN main.dim_date d ON d.date_key = l.purchase_date_key
        WHERE {' AND '.join(where)}""", params)


def figures(con, metrics: list[str], split: str | None = None, lowest: bool = False, by_date: bool = False,
            states: list[str] = ()) -> str:
    """The metrics in total, or for the first groups of one split."""
    label, group, smallest, _ = SPLITS[split] if split else ("", "''", 0, "")
    columns = ", ".join(f'{METRICS[m][1]} AS "{METRICS[m][0]}"' for m in metrics)
    first = METRICS[metrics[0]]
    having = f"count(*) {SALE} >= {smallest}" if metrics[0] in AVERAGES else f"{first[1]} > 0"
    only = f"AND state IN ({', '.join('?' * len(states))})" if states else ""
    order = f'"{label}"' if by_date else f'"{first[0]}" {"ASC" if lowest else "DESC"} NULLS LAST, 1'
    sql = f"""
        WITH g AS (
            SELECT order_id, {group} AS part, any_value(customer) AS customer, bool_or(sale) AS sale,
                   sum(item) AS items, sum(price)::DOUBLE AS revenue, sum(freight_value)::DOUBLE AS freight,
                   any_value(delivery_days) AS delivery_days, any_value(is_late) AS is_late,
                   any_value(review_score) AS rating
            FROM sel WHERE {group} IS NOT NULL {only} GROUP BY ALL)
        SELECT {f'part AS "{label}", ' if split else ''}{columns} FROM g
        {f'GROUP BY part HAVING {having} ORDER BY {order} LIMIT {24 if by_date else 8}' if split else ''}"""
    df = con.execute(sql, list(states)).df()
    if "Units sold" in df:
        df["Units sold"] = df["Units sold"].fillna(0).astype(int)
    if not split:
        return f"### Total\n{lines(df)}"
    if by_date or df.empty:
        return f"### By {label.lower()}, in order of time\n{lines(df)}"
    # Small models sometimes read the wrong row, so the first one is spelled out.
    rank = "lowest" if lowest else "highest"
    return (f"### By {label.lower()}, {rank} {first[0]} first\n"
            f"The {label.lower()} with the {rank} {first[0]} is {df[label].iloc[0]}: "
            f"{lines(df[[first[0]]].head(1)).split(': ')[-1]}.\n{lines(df)}")


def order_status(con) -> str:
    return table(con, "Number of orders by status", """
        WITH o AS (SELECT DISTINCT order_id, order_status FROM sel)
        SELECT CASE order_status WHEN 'shipped' THEN 'shipped, not delivered yet' ELSE order_status END AS "Status",
               count(*) AS "Orders", 100.0 * count(*) / sum(count(*)) OVER () AS "Share of all orders (%)"
        FROM o GROUP BY 1
        UNION ALL SELECT 'all orders', count(*), 100.0 FROM o
        ORDER BY 2 DESC""")


def canceled_orders(con) -> str:
    """Canceled orders as in the rest of the project: status canceled or unavailable."""
    canceled, unavailable, total = con.execute("""
        SELECT count(DISTINCT order_id) FILTER (WHERE order_status = 'canceled'),
               count(DISTINCT order_id) FILTER (WHERE order_status = 'unavailable'),
               count(DISTINCT order_id) FROM sel""").fetchone()
    both = canceled + unavailable
    return (f"### Canceled orders\n- Number of canceled orders: {both:,} ({canceled:,} canceled + {unavailable:,} "
            f"unavailable)\n- Share of all orders (%): {100 * both / max(total, 1):.2f}\n- All orders: {total:,}")


def payment_methods(con) -> str:
    return table(con, "Payment methods (one order can have several payments)", """
        SELECT payment_type AS "Payment method", count(DISTINCT order_id) AS "Orders", count(*) AS "Payments",
               100.0 * count(*) / sum(count(*)) OVER () AS "Share of payments (%)",
               sum(payment_value)::DOUBLE AS "Value (R$)", avg(payment_installments) AS "Average installments"
        FROM main.fact_payments WHERE order_id IN (SELECT order_id FROM sel WHERE sale)
        GROUP BY 1 ORDER BY 3 DESC""")


def customers(con) -> str:
    return table(con, "Customers", """
        SELECT count(*) AS "Customers", count(*) FILTER (WHERE days > 1) AS "Returning customers",
               100.0 * avg((days > 1)::INT) AS "Repeat purchase rate (%)"
        FROM (SELECT customer, count(DISTINCT purchase_date_key) AS days
              FROM sel WHERE sale AND item = 1 GROUP BY 1)""")


def stars(con) -> str:
    return table(con, "Reviews by number of stars", """
        SELECT review_score AS "Stars", count(*) AS "Reviews",
               100.0 * count(*) / sum(count(*)) OVER () AS "Share of reviews (%)"
        FROM v_reviews WHERE order_id IN (SELECT order_id FROM sel) GROUP BY 1 ORDER BY 1 DESC""")


def counts(con, splits: list[str]) -> str:
    """How many different products, sellers... were sold."""
    names = {"product": "product_id", "seller": "seller_id", "category": "category", "city": "city || state",
             "state": "state"}
    columns = ", ".join(f'count(DISTINCT {names[s]}) AS "Different {SPLITS[s][0].lower()} count"'
                        for s in splits if s in names)
    return table(con, "Counts", f"SELECT {columns} FROM sel WHERE sale AND item = 1") if columns else ""


def question_context(con, question: str, categories: list[str]) -> tuple[str, str]:
    """The figures about the topic of the question, and the state or category it names.
    Only these: with other tables next to them, a small model answers from the wrong one."""
    words = plain(question)
    states = named_states(question)
    state, category = find_topics(question, categories)
    state = state if len(states) < 2 else None  # two states are compared, not selected
    found = [f"state {state}"] * bool(state) + [f"category {category}"] * bool(category)

    metrics = [m for m, (_, _, pattern) in METRICS.items() if re.search(pattern, words)]
    splits = [s for s, (*_, pattern) in SPLITS.items() if re.search(pattern, words)]
    status, payment, complaint, advice = (bool(re.search(p, words)) for p in (
        STATUS_WORDS, PAYMENT_WORDS, COMPLAINT_WORDS, ADVICE_WORDS))
    if "late" in metrics and "days" in metrics and not re.search(r"\btimes?\b|\bdays\b|tempo|giorni", words):
        metrics.remove("days")  # "late deliveries" is not about the delivery time
    if not metrics and re.search(r"customer|client|buyer", words) and not (payment or complaint):
        metrics = ["customers"]

    # Months and years named in the question
    years = re.findall(r"\b20\d\d\b", words)
    month = next((i % 12 + 1 for i, name in enumerate(MONTH_NAMES + MONTHS)
                  if re.search(rf"\b{name}\b" if name != "may" else r"\b(in|of) may\b|\bmay 20", words)), None)
    if len(years) > 1:
        splits.append("year")
    if len(states) > 1:
        splits.append("state")
    done = {name for name, chosen in (("category", category), ("state", state), ("year", len(years) == 1),
                                       ("month", month)) if chosen}
    splits = [s for s in dict.fromkeys(splits) if s not in done]
    if "category" in splits and "product" in splits:  # "product categories"
        splits.remove("product")

    # Advice about one state or category: the detailed comparison with Brazil
    if advice and state and not (status or payment):
        late = "late" in metrics or "days" in metrics
        return (late_deliveries if late and "rating" not in metrics else state_ratings)(con, state), ", ".join(found)
    if advice and category and not (status or payment):
        return category_reviews(con, category), ", ".join(found)

    select_orders(con, state, category, "seller" in splits, years, month)
    parts = []
    if complaint:
        chosen = "order_id IN (SELECT order_id FROM sel)"
        parts += [negative_by_delivery(con, chosen, []), review_sample(con, chosen, [])]
    if status and not (splits and "canceled" in metrics):
        parts.append(canceled_orders(con) if re.search(r"cancel|annullat", words) else order_status(con))
    if payment:
        parts.append(payment_methods(con))
        metrics = [m for m in metrics if m not in ("orders", "customers", "revenue")] if not splits else metrics
    if "customers" in metrics and not splits:
        parts.append(customers(con))
        metrics.remove("customers")
    if "rating" in metrics and not splits:
        parts.append(stars(con))

    ranking = re.search("|".join((MOST, LOWEST, WORST, BEST)), words)
    if re.search(r"how many|number of|quant[ie]\b|numero di", words):
        parts.append(counts(con, splits))
        if parts[-1] and not metrics and not ranking:
            splits = []  # "how many sellers are there?" needs only the count
    named = state or category or states
    if splits or metrics or (named and not any(parts)):
        worst, best = re.search(WORST, words), re.search(BEST, words)
        if not metrics:
            metrics = ["rating"] if worst else ["units"] if splits == ["product"] else ["revenue"]
        if "product" in splits and metrics == ["orders"]:
            metrics = ["units"]
        bad = metrics[0] in ("canceled", "late", "days")  # the higher, the worse
        lowest = bool(re.search(LOWEST, words) or (best if bad else worst))
        if splits or not (status and set(metrics) <= {"canceled", "orders"}):
            shown = list(dict.fromkeys(metrics + ["orders"] + (["revenue", "rating"] if advice or named else [])))
            if splits and ranking and metrics[0] in AVERAGES:
                shown = metrics  # next to a rate, the model ranks by the number of orders instead
            if splits:
                compared = states if len(states) > 1 else []
                parts += [figures(con, shown, s, lowest, s == "year" or (s == "month" and not ranking), compared)
                          for s in splits[:2]]
            if not (splits and ranking):
                parts.append(figures(con, shown))
    general = set(metrics) <= {"rating", "late", "days", "revenue", "orders"}
    if advice and general and not (status or payment or complaint):
        parts = [overview(con)]  # "what should we improve?"
    parts = [p for p in parts if p]
    if not parts:
        return NO_DATA, ", ".join(found)

    chosen = []
    if state:
        chosen.append(f"{'sellers' if 'seller' in splits else 'customers'} in {STATE_NAMES[state]} ({state})")
    if category:
        chosen.append(f"category {category}")
    if years:
        chosen.append(f"year {' and '.join(years)}")
    if month:
        chosen.append(f"month {calendar.month_name[month]}")
    note = "" if status else "Canceled and unavailable orders are left out.\n"
    head = (f"These figures cover only: {', '.join(chosen)}.\n" if chosen else "") + note
    return head + "\n" + "\n\n".join(parts), ", ".join(found)


# ---------- The model ----------
def installed_models() -> list[str] | None:
    """Models installed in Ollama, or None when Ollama is not running."""
    try:
        return sorted(m.model for m in ollama.list().models)
    except Exception:  # Ollama not installed or not running
        return None


def has_reviews(prompt: str) -> bool:
    return "negative reviews (Portuguese)" in prompt


# Without accents. None of these is a common word in English, Portuguese or Spanish.
ITALIAN_WORDS = set("""perche quali quale quanti quante che sono il gli di della delle degli nel nella nelle piu
    vanno dovremmo possiamo abbiamo hanno migliorare consegna consegne ritardo ritardi
    recensione recensioni valutazione valutazioni clienti categorie venditori vendite pagamenti ordini prodotti
    spedizione spedizioni ordine prodotto venditore pagamento fatturato annullati stati citta mese mesi""".split())


def build_prompt(task: str, context: str, scope: str) -> str:
    """The data, the question and the answer format. Small models follow instructions
    best when they come right next to the question."""
    words = plain(task)
    italian = bool(ITALIAN_WORDS & set(re.findall(r"[a-z]+", words)))
    data = readable(f"Data for {scope}:\n\n{context}")
    if context == NO_DATA:
        return data + (f"\n\nDomanda: {task}\nRispondi in italiano, con una frase: i dati disponibili non contengono "
                       "questa informazione.\nRisposta in italiano:" if italian else
                       f"\n\nQuestion: {task}\nReply in English, in one sentence: the available data does not "
                       "contain this information.\nAnswer in English:")
    if not (re.search(ADVICE_WORDS, words) or has_reviews(context)):
        return data + (f"\n\nDomanda: {task}\nRispondi solo a questa domanda, in italiano, con una, due o tre frasi "
                       "complete che dicono che cosa significa ogni numero. Usa i numeri esatti dei dati. "
                       "Se i dati non contengono la risposta, dillo.\nRisposta in italiano:" if italian else
                       f"\n\nQuestion: {task}\nAnswer only this question, in English, in one to three full sentences "
                       "that say what each number means. Use the exact numbers from the data. "
                       "If the data does not contain the answer, say so.\nAnswer in English:")

    # A question that asks for causes or advice gets a short report.
    sections = ["**Diagnosis**: 3 to 5 bullet points, each with a number from the data"]
    if has_reviews(context):
        sections.append(f"{REVIEW_SECTION}: 2 or 3 themes from the review sample, "
                        "each with one short quote translated into the language of the answer")
    sections += ["**Recommended actions**: 3 numbered, concrete actions",
                 "**Caveats**: 1 or 2 bullet points"]
    layout = "\n".join(f"{i}. {s}" for i, s in enumerate(sections, 1))
    prompt = (f"{data}\n\nAnswer the question in Markdown, in under 300 words, with exactly these sections, "
              f"in this order:\n{layout}\n\nKeep the titles in bold, without the instructions that follow them.\n")
    if italian:
        titles = "**Diagnosi**, " + "**Cosa dicono i clienti**, " * has_reviews(context)
        quotes = ("Le recensioni sono in portoghese: scrivi ogni citazione solo in italiano, già tradotta.\n"
                  * has_reviews(context))
        titles += "**Azioni consigliate**, **Avvertenze**"
        return prompt + (f"Rispondi interamente in italiano. Titoli: {titles}.\n"
                         f"{quotes}Traduci anche i nomi dei dati: Valutazione media, Consegne in ritardo, "
                         "Recensioni negative, Tempo medio di consegna, Articoli da venditori dello stesso stato.\n\n"
                         f"Domanda: {readable(task)}\nRisposta in italiano"
                         f"{', citazioni comprese' * has_reviews(context)}:")
    quotes = "The reviews are in Portuguese: write every quote only in English.\n" * has_reviews(context)
    return prompt + f"{quotes}\nQuestion: {readable(task)}\nAnswer in English:"


def ask(model: str, prompt: str) -> Iterator[str]:
    """Stream the answer line by line."""
    # Reports (with bold titles) get some freedom and room. Direct answers get none, to copy the figures
    # exactly. The length limit stops the model when it repeats itself without end.
    temperature, longest = (0.2, 900) if "**" in prompt else (0, 250)
    stream = ollama.chat(
        model=model, stream=True,
        messages=[{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": prompt}],
        options={"temperature": temperature, "num_ctx": 8192, "num_predict": longest},
    )
    # "### Title" lines become bold text, so they do not look bigger than the question.
    lines = (f"**{line.strip().strip('#* ').rstrip(':')}**\n" if line.lstrip().startswith("#") else line
             for line in by_line(chunk.message.content for chunk in stream))
    # Safety net: without reviews, a "What customers say" section can only be made up.
    yield from lines if has_reviews(prompt) else drop_section(lines, REVIEW_SECTION)


def by_line(pieces: Iterator[str]) -> Iterator[str]:
    """Regroup the streamed pieces into whole lines."""
    buffer = ""
    for piece in pieces:
        buffer += piece
        while "\n" in buffer:
            line, buffer = buffer.split("\n", 1)
            yield line + "\n"
    if buffer:
        yield buffer


def drop_section(lines: Iterator[str], header: str) -> Iterator[str]:
    """Leave out one bold-titled section, up to the next bold title."""
    name = header.strip("*").lower()
    skipping = False
    for line in lines:
        text = line.strip()
        # A title is "### Title" or a line in bold such as "**Title**" or "**Title**:"
        if text.startswith("#") or (text.startswith("**") and text.rstrip(":").endswith("**")):
            skipping = text.strip("#*: ").lower().startswith(name)
        if not skipping:
            yield line
