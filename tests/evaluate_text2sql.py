"""How often does the text-to-SQL assistant find the right answer? (execution accuracy)

Each question has a query written by hand. The query of the model may be different: what counts is
that it finds the same values. Run it again after every change to the model, the prompt or
src/schema_card.py. Ollama must be running. It takes about four minutes on a processor.

    python tests/evaluate_text2sql.py                       all the questions, with the default model
    python tests/evaluate_text2sql.py --model llama3.2      another model
    python tests/evaluate_text2sql.py --only 3 8              some questions only
"""
import argparse
import itertools
import sys
import time
from collections import Counter
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.stdout.reconfigure(encoding="utf-8")
import text2sql  # noqa: E402

RATED = "(SELECT DISTINCT order_id, {}, review_score FROM v_items WHERE review_score IS NOT NULL)"
UNANSWERABLE = None  # the right reply is a clarification

# (question, correct query). For a question about "the first", only the first rows are compared.
QUESTIONS = [
    ("How many customers do we have?",
     "SELECT count(DISTINCT customer_unique_id) FROM v_orders"),
    ("What was the total revenue in 2018?",
     "SELECT sum(price) FROM v_items WHERE year = 2018"),
    ("Which are the 5 states with the most orders?",
     "SELECT customer_state, count(*) FROM v_orders GROUP BY 1 ORDER BY 2 DESC LIMIT 5"),
    ("What is the average delivery time in São Paulo?",
     "SELECT avg(delivery_days) FROM v_orders WHERE customer_state = 'SP'"),
    ("Which state has the highest percentage of late deliveries?",
     "SELECT customer_state, 100 * avg(is_late) AS p FROM v_orders GROUP BY 1 HAVING count(*) >= 50 "
     "ORDER BY p DESC LIMIT 1"),
    ("What are the 3 worst rated categories?",
     f"SELECT category, avg(review_score) AS r FROM {RATED.format('category')} GROUP BY 1 "
     "HAVING count(*) >= 50 ORDER BY r LIMIT 3"),
    ("How many orders were canceled in total?",
     "SELECT count(*) FROM v_all_orders WHERE order_status IN ('canceled', 'unavailable')"),
    ("What is the average order value by year?",
     "SELECT year, avg(order_value) FROM v_orders GROUP BY 1"),
    ("How many payments were made with a voucher?",
     "SELECT count(*) FROM v_payments WHERE payment_type = 'voucher'"),
    ("What is the average number of installments for credit card payments?",
     "SELECT avg(payment_installments) FROM v_payments WHERE payment_type = 'credit_card'"),
    ("On which day of the week do we receive the most orders?",
     "SELECT dayname(purchase_date) AS d, count(*) FROM v_orders GROUP BY 1 ORDER BY 2 DESC LIMIT 1"),
    ("Which 5 cities have the most customers?",
     "SELECT customer_city, count(DISTINCT customer_unique_id) AS n FROM v_orders GROUP BY 1 "
     "ORDER BY n DESC LIMIT 5"),
    ("How many returning customers do we have?",
     "SELECT count(*) FROM (SELECT 1 FROM v_orders GROUP BY customer_unique_id "
     "HAVING count(DISTINCT purchase_date) >= 2)"),
    ("What percentage of items is bought from a seller in the same state as the customer?",
     "SELECT 100 * avg((customer_state = seller_state)::INT) FROM v_items"),
    ("What was our advertising budget in 2018?", UNANSWERABLE),
    ("Quanti ordini abbiamo ricevuto a novembre 2017?",
     "SELECT count(*) FROM v_orders WHERE month = DATE '2017-11-01'"),
    ("Quanto abbiamo incassato nella categoria giocattoli?",
     "SELECT sum(price) FROM v_items WHERE category = 'toys'"),
    ("Qual è la valutazione media degli ordini in Bahia?",
     "SELECT avg(review_score) FROM v_orders WHERE customer_state = 'BA'"),
    ("Quante recensioni negative ci sono nel 2018?",
     "SELECT count(*) FROM v_reviews WHERE review_score <= 2 AND year = 2018"),
    ("Quali sono i 5 prodotti più venduti?",
     "SELECT product_id, count(*) AS n FROM v_items GROUP BY 1 ORDER BY n DESC, 1 LIMIT 5"),
    ("Quali sono i 3 venditori con più ordini?",
     "SELECT seller_id, count(DISTINCT order_id) AS n FROM v_items GROUP BY 1 ORDER BY n DESC LIMIT 3"),
    ("Qual è il metodo di pagamento più usato?",
     "SELECT payment_type, count(*) AS n FROM v_payments GROUP BY 1 ORDER BY n DESC LIMIT 1"),
    ("Quanto costa in media la spedizione di un articolo in Amazonas?",
     "SELECT avg(freight_value) FROM v_items WHERE customer_state = 'AM'"),
    ("Qual è l'indirizzo email dei nostri clienti?", UNANSWERABLE),
    ("What is the total freight paid in 2017?",
     "SELECT sum(freight_value) FROM v_items WHERE year = 2017"),
    ("Which category has the highest average item price?",
     "SELECT category, avg(price) AS p FROM v_items GROUP BY 1 HAVING count(*) >= 50 ORDER BY p DESC LIMIT 1"),
    ("How many orders arrived more than 10 days late?",
     "SELECT count(*) FROM v_orders WHERE delay_days > 10"),
    ("What percentage of reviews have 5 stars?",
     "SELECT 100 * avg((review_score = 5)::INT) FROM v_reviews"),
    ("Which month of 2018 had the highest revenue?",
     "SELECT month, sum(price) AS r FROM v_items WHERE year = 2018 GROUP BY 1 ORDER BY r DESC LIMIT 1"),
    ("How many different products were sold in the category auto?",
     "SELECT count(DISTINCT product_id) FROM v_items WHERE category = 'auto'"),
    ("What is the average rating of the orders that arrived late?",
     "SELECT avg(review_score) FROM v_orders WHERE is_late = 1"),
    ("Quanti venditori ci sono nello stato di São Paulo?",
     "SELECT count(DISTINCT seller_id) FROM v_items WHERE seller_state = 'SP'"),
    ("Qual è il valore medio degli ordini a Rio de Janeiro?",
     "SELECT avg(order_value) FROM v_orders WHERE customer_state = 'RJ'"),
    ("Quanti ordini sono stati pagati con boleto a marzo 2018?",
     "SELECT count(DISTINCT order_id) FROM v_payments WHERE payment_type = 'boleto' AND month = DATE '2018-03-01'"),
    ("Quali sono le 3 categorie con più recensioni negative?",
     f"SELECT category, count(*) AS n FROM {RATED.format('category')} WHERE review_score <= 2 "
     "GROUP BY 1 ORDER BY n DESC LIMIT 3"),
    ("In quale stato i clienti aspettano di più la consegna?",
     "SELECT customer_state, avg(delivery_days) AS d FROM v_orders GROUP BY 1 HAVING count(*) >= 50 "
     "ORDER BY d DESC LIMIT 1"),
]


def normal(value):
    """The same value written in different ways becomes equal: 3.90 and 3.9, 2018-05-01 and 2018-05."""
    if value is None or pd.isna(value):
        return None
    if hasattr(value, "strftime"):
        value = value.strftime("%Y-%m-%d")
    try:
        return round(float(value), 1)
    except ValueError:
        return str(value).strip().lower().removesuffix("-01")


def same_result(rows: pd.DataFrame, correct: pd.DataFrame, ranking: bool) -> bool:
    """True when every column of the correct result is also in the rows, on the same rows.
    Names, order and additional columns do not matter. A ranking may go on after the first places."""
    if ranking:
        rows = rows.head(len(correct))
    if len(rows) != len(correct):
        return False
    wanted, found = ([[normal(v) for v in df[c]] for c in df] for df in (correct, rows))
    target = Counter(zip(*wanted))
    return any(Counter(zip(*columns)) == target for columns in itertools.permutations(found, len(wanted)))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default=text2sql.DEFAULT_MODEL)
    parser.add_argument("--only", type=int, nargs="+", help="numbers of the questions")
    args = parser.parse_args()
    chosen = args.only or range(1, len(QUESTIONS) + 1)
    right, start = 0, time.time()
    for n in chosen:
        question, sql = QUESTIONS[n - 1]
        result = text2sql.ask(args.model, question)
        if sql is UNANSWERABLE:
            ok = result.clarification is not None
        else:
            # The name of the best group is enough: the number next to it is optional.
            correct, ranking = text2sql.run(sql), "ORDER BY" in sql
            ok = result.rows is not None and same_result(
                result.rows, correct.iloc[:, :1] if ranking else correct, ranking)
        right += ok
        retries = f", {len(result.failed)} corrected" if result.failed else ""
        print(f"{'OK' if ok else 'WRONG':<6}{n:>2}. {question} ({result.seconds:.0f}s{retries})", flush=True)
        if not ok:
            print("      " + (result.sql or f"CLARIFICATION: {result.clarification}" if result.sql or
                              result.clarification else str(result.failed[-1])).replace("\n", "\n      "), flush=True)
    print(f"\n{args.model}: {right} of {len(chosen)} right ({right / len(chosen):.0%}) "
          f"in {time.time() - start:.0f} seconds")


if __name__ == "__main__":
    main()
