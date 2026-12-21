"""Check the parts of the text-to-SQL assistant that do not need the language model: the examples given
to the model, the check on its queries and the protections of the connection.

Run with: python tests/test_text2sql.py
"""
import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.stdout.reconfigure(encoding="utf-8")
import text2sql as t  # noqa: E402
from evaluate_text2sql import QUESTIONS  # noqa: E402
from schema_card import EXAMPLES, VIEWS  # noqa: E402

errors = 0


def expect(name: str, ok: bool) -> None:
    global errors
    errors += not ok
    print(f"{'OK' if ok else 'ERROR':<7}{name}")


def refused(function, *args, error=(t.Rejected, duckdb.Error)) -> bool:
    try:
        function(*args)
    except error:
        return True
    return False


# ---------- The knowledge given to the model is correct ----------
for example in EXAMPLES:
    if example["sql"].startswith("CLARIFICATION"):
        expect(f"example: {example['en']}", refused(t.check, example["sql"], error=t.Clarification))
    else:
        expect(f"example: {example['en']}", len(t.run(t.check(example["sql"]))) > 0)
examples = {q for e in EXAMPLES for q in (e["en"], e["it"])}
expect("no evaluation question among the examples", not examples & {q for q, _ in QUESTIONS})
with t.connect() as con:
    for view, card in VIEWS.items():
        columns = {row[0] for row in con.execute(f"DESCRIBE {view}").fetchall()}
        expect(f"the columns described for {view} exist", set(card["columns"]) <= columns)

# ---------- Only one SELECT goes through ----------
QUERY = "SELECT count(*) FROM v_orders"
for name, reply in {
    "plain": QUERY + ";", "in a code block": f"```sql\n{QUERY};\n```", "after some words": f"Here it is:\n{QUERY}",
    "after some reasoning": f"<think>SELECT or not?</think>{QUERY}",
}.items():
    expect(f"accepted {name}", t.check(reply) == QUERY)
for reply in ("SELECT 1; DELETE FROM fact_payments", "DROP TABLE fact_payments", "UPDATE v_orders SET year = 0",
              "WITH a AS (SELECT 1) DELETE FROM fact_payments", "COPY v_orders TO 'orders.csv'",
              "ATTACH 'other.db'", "PRAGMA version", "SELEC 1", "", "I cannot answer"):
    expect(f"refused: {reply or '(empty)'}", refused(t.check, reply))
expect("a comment cannot hide a statement", len(t.run(t.check(QUERY + " -- ; DROP TABLE v_orders"))) == 1)

# ---------- Second barrier: the connection itself, in case something passes the check ----------
for sql in ("SELECT * FROM read_text('README.md')", "SELECT * FROM 'data/olist_sellers_dataset.csv'",
            "CREATE TABLE warehouse.main.new_table (i INTEGER)", "SET enable_external_access = true"):
    expect(f"blocked: {sql}", refused(t.run, sql))
expect("the original tables are not visible", refused(t.run, "SELECT * FROM fact_payments"))
expect(f"at most {t.MAX_ROWS} rows", len(t.run("SELECT * FROM v_orders")) == t.MAX_ROWS)
t.MAX_SECONDS = 1
expect("a query that is too slow is stopped", refused(
    t.run, "SELECT count(*) FROM v_items a, v_items b, v_items c WHERE a.price + b.price > c.price", error=t.Rejected))

# ---------- Help for the model ----------
expect("state found by name", "'SP'" in t.hints("Quanti ordini a São Paulo?")[0])
expect("a city is not taken for a state", not t.hints("How many orders in the city of São Paulo?"))
expect("month in English", "DATE '2018-05-01'" in t.hints("Orders in May 2018")[0])
expect("month in Italian", "DATE '2017-11-01'" in t.hints("Ordini a novembre 2017")[0])
expect("Italian category", "'toys'" in t.hints("Le vendite di giocattoli")[0])
italian = [e["it"] for e in EXAMPLES]
english = [e["en"] for e in EXAMPLES] + ["Show the number of orders per month in 2018", "Where do orders come from?"]
payments = t.run("SELECT payment_type, count(*) AS payments FROM v_payments GROUP BY 1 ORDER BY 2 DESC")
expect("facts of a ranking", t.key_facts(payments, False).startswith(
    "Ranking by payments, highest first: 1. credit card (75,905), 2. boleto"))
expect("Italian numbers", t.written("late_pct", 1234.5, True) == "1.234,50%")
given = "1. audio (11,78%), 2. giocattoli (1.234)"
expect("numbers of the result accepted", not t.invented_numbers("Audio 11,8%, poi 1.234 e 1,234 nel 3 caso", given, True))
expect("invented number found", t.invented_numbers("Audio 11,78% e farmacia 6,91%", given, True) == {"6,91"})
expect("Italian questions recognized", all(map(t.is_italian, italian)))
expect("English questions recognized", not any(map(t.is_italian, english)))

print(f"\n{'All checks OK' if not errors else f'{errors} errors'}")
sys.exit(1 if errors else 0)
