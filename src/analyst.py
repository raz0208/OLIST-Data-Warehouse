"""AI analyst: collect aggregated data from the warehouse and ask a local LLM through Ollama.

The model never sees raw tables. It gets a few small summaries (state or category against
Brazil as a whole) and, for review questions, a sample of negative reviews.
"""
import re
import unicodedata
from typing import Iterator

import ollama
import pandas as pd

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
You receive aggregated data from the company's data warehouse and sometimes a sample of customer reviews written in Portuguese.

Your readers are business managers. They do not know the database.

# Language
Answer in the language of the question: English question, English answer; Italian question, Italian answer.
For any other language, answer in English. The data is in English and Portuguese: that never changes your language.

# Data
- Use only the data you are given. Cite the numbers you rely on. If the data cannot answer something, say so.
- Start from the section "Largest differences from Brazil", when there is one: it lists what is most unusual.
- Use every table you are given. Do not claim that data is missing when a table covers it.
- Ratings go from 1 to 5. "negative" means a rating of 1 or 2. "late" means delivered after the estimated date.
- Never invent customer quotes. Quote only reviews from a section called "Sample of ... negative reviews",
  and always translate them into the language of the answer: never quote Portuguese.

# Readable names
Names with underscores, such as avg_rating or office_furniture, are database codes. Never show them.
Write the readable name instead, in the language of the answer.

# Format
Markdown, under 300 words, using exactly the sections the question asks for."""

REVIEW_SECTION = "**What customers say**"



# ---------- Context: small tables from the warehouse ----------
def table(con, title: str, sql: str, params=()) -> str:
    df = con.execute(sql, list(params)).df()
    body = df.to_string(index=False, float_format=lambda v: f"{v:,.2f}") if len(df) else "(no data)"
    return f"### {title}\n{body}"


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
    fmt = lambda v: f"{v:,.2f}"  # noqa: E731
    return (f"### Largest differences from Brazil\n{top}\n\n"
            f"### Orders compared with Brazil\n{orders.to_string(index=False, float_format=fmt)}\n\n"
            f"### Items compared with Brazil\n{items.to_string(index=False, float_format=fmt)}")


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


TIME_WORDS = ("month", "time", "trend", "season", "year", "growth", "grow", "2016", "2017", "2018",
              "when", "peak", "black friday", "christmas")
PAYMENT_WORDS = ("pay", "boleto", "card", "installment", "voucher", "debit", "credit")


def overview(con, question: str = "") -> str:
    """General figures for free questions. Month and payment tables only when the question
    is about them: fewer tables mean fewer mix-ups for a small model."""
    words = plain(question)
    tables = [
        table(con, "Headline figures", """
            SELECT (SELECT sum(price) FROM v_items) AS revenue_brl,
                   count(*) AS orders, avg(review_score) AS avg_rating,
                   100 * avg(is_late) AS late_pct, avg(delivery_days) AS delivery_days
            FROM v_orders"""),
        table(con, "By customer state", """
            SELECT customer_state AS state, count(*) AS orders, avg(review_score) AS avg_rating,
                   100 * avg(is_late) AS late_pct, avg(delivery_days) AS delivery_days
            FROM v_orders GROUP BY 1 ORDER BY orders DESC"""),
        table(con, "Top 10 categories by revenue", """
            SELECT category, sum(price) AS revenue_brl, count(DISTINCT order_id) AS orders,
                   avg(review_score) AS avg_rating
            FROM v_items GROUP BY 1 ORDER BY revenue_brl DESC LIMIT 10"""),
        table(con, "Lowest rated product categories (at least 200 rated orders)", """
            SELECT category, count(*) AS rated_orders, avg(review_score) AS avg_rating,
                   100 * avg((review_score <= 2)::INT) AS negative_reviews_pct,
                   count(*) FILTER (WHERE review_score <= 2) AS negative_reviews,
                   100 * avg(is_late) AS late_deliveries_pct
            FROM (SELECT DISTINCT i.order_id, i.category, o.review_score, o.is_late
                  FROM v_items i JOIN v_orders o USING (order_id)
                  WHERE o.review_score IS NOT NULL)
            GROUP BY 1 HAVING count(*) >= 200 ORDER BY avg_rating LIMIT 8"""),
    ]
    if any(w in words for w in TIME_WORDS):
        tables.append(table(con, "By month of purchase (these are months, not categories)", """
            SELECT strftime(month, '%Y-%m') AS month, count(*) AS orders,
                   100 * avg(is_late) AS late_pct, avg(review_score) AS avg_rating
            FROM v_orders GROUP BY 1 HAVING count(*) >= 100 ORDER BY 1"""))
    if any(w in words for w in PAYMENT_WORDS):
        tables.append(table(con, "Payment methods", """
            SELECT payment_type, count(*) AS payments, sum(payment_value) AS value_brl,
                   avg(payment_installments) AS avg_installments
            FROM v_payments GROUP BY 1 ORDER BY payments DESC"""))
    return "\n\n".join(tables)


def plain(text: str) -> str:
    """Lowercase, without accents: 'São Paulo' -> 'sao paulo'"""
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()


def find_topics(question: str, categories: list[str]) -> tuple[str | None, str | None]:
    """The first state and category named in a question, if any."""
    words = plain(question)
    state = next((code for code in STATE_NAMES if re.search(rf"\b{code}\b", question)), None)
    # Longest names first, so "rio grande do sul" wins over "rio de janeiro"... and "para" alone
    # is too common a Portuguese word to count as Pará.
    for code, name in sorted(STATE_NAMES.items(), key=lambda kv: -len(kv[1])):
        if state is None and code != "PA" and re.search(rf"\b{plain(name)}\b", words):
            state = code
    category = next((c for c in sorted(categories, key=len, reverse=True)
                     if re.search(rf"\b{c.replace('_', '[ _]')}\b", words)), None)
    return state, category


def question_context(con, question: str, categories: list[str]) -> tuple[str, str]:
    """Overview data, plus details on the state or category the question names."""
    state, category = find_topics(question, categories)
    parts, found = [overview(con, question)], []
    if state:
        parts.append(f"## Details for {state} ({STATE_NAMES[state]})\n" + state_ratings(con, state))
        found.append(f"state {state}")
    if category:
        parts.append(f"## Details for category {category}\n" + category_reviews(con, category))
        found.append(f"category {category}")
    return "\n\n".join(parts), ", ".join(found)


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
    spedizione spedizioni""".split())


def build_prompt(task: str, context: str, scope: str) -> str:
    """The question, the data, and the answer format. Small models follow instructions
    best when they come right next to the question."""
    sections = ["**Diagnosis**: 3 to 5 bullet points, each with a number from the data"]
    if has_reviews(context):
        sections.append(f"{REVIEW_SECTION}: 2 or 3 themes from the review sample, "
                        "each with one short quote translated into the language of the answer")
    sections += ["**Recommended actions**: 3 numbered, concrete actions",
                 "**Caveats**: 1 or 2 bullet points"]
    layout = "\n".join(f"{i}. {s}" for i, s in enumerate(sections, 1))
    prompt = (f"Question: {task}\n\nData scope: {scope}\n\n{context}\n\n"
              "Readable names to use instead of the database codes:\n"
              "avg_rating = Average rating; negative_reviews_pct = Negative reviews (%); "
              "late_pct and late_deliveries_pct = Late deliveries (%); "
              "delivery_days and avg_delivery_days = Average delivery time (days); "
              "avg_promised_days = Promised delivery time (days); not_delivered_pct = Orders not delivered (%); "
              "avg_price = Average price (R$); avg_freight = Average shipping cost (R$); "
              "freight_as_pct_of_price = Shipping cost as % of price; "
              "items_from_local_sellers_pct = Items from sellers in the same state (%); "
              "revenue_brl = Revenue (R$); value_brl = Payment value (R$); avg_installments = Average installments.\n"
              "Any other code, categories included: replace the underscores with spaces.\n"
              "Write \"Late deliveries: X%\", never \"late_pct of X%\". Write \"Office furniture\", never "
              "\"office_furniture\". Write \"Home comfort\", never \"home_confort\".\n\n"
              f"Answer the question with exactly these sections, in this order:\n{layout}\n\n"
              "Keep the titles in bold. Use readable names only, no underscores.\n\n")
    # Small models do not follow "if the question is in Italian" reliably: give them one direct instruction.
    if ITALIAN_WORDS & set(re.findall(r"[a-z]+", plain(task))):
        titles = "**Diagnosi**, " + ("**Cosa dicono i clienti**, " if has_reviews(context) else "")
        return prompt + (f"Rispondi interamente in italiano. Titoli: {titles}**Azioni consigliate**, **Avvertenze**.\n"
                         "Le recensioni sono in portoghese: scrivi ogni citazione solo in italiano, già tradotta.\n"
                         "Usa nomi leggibili, senza trattini bassi: Valutazione media, Consegne in ritardo, "
                         "Recensioni negative. Scrivi i nomi delle categorie con gli spazi.\n\n"
                         f"Domanda: {task}\nRisposta in italiano, citazioni comprese:")
    return prompt + ("The titles above are in English. If the question is in Italian, translate them and write all the text "
                     "in Italian, customer quotes included. If the question is in English, keep them and write in English, "
                     "customer quotes included.\n\n"
                     f"Question: {task}\n"
                     "Answer, in the language of the question and with readable names (no underscores):")


def ask(model: str, prompt: str) -> Iterator[str]:
    """Stream the answer line by line."""
    stream = ollama.chat(
        model=model, stream=True,
        messages=[{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": prompt}],
        options={"temperature": 0.2, "num_ctx": 8192},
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
