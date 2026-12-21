"""What the database cannot say about itself: meanings, business rules and solved examples.

src/text2sql.py puts all of this in the prompt, next to the structure and the values that it
reads from the warehouse. When the assistant gets a question wrong, this is the file to edit:
- a concept it does not know (what is a "loyal" customer?) -> add a line to RULES
- a query it cannot write (how do I compare two years?)    -> add an example to EXAMPLES
Then run tests/evaluate_text2sql.py to see whether the accuracy went up.
"""

# The data stops in 2018: "last month" cannot depend on the day the question is asked.
TODAY = "2018-08-31"

# The views the assistant can query (sql/views.sql), with the columns whose name is not enough.
VIEWS = {
    "v_items": {
        "about": "one row per item sold. Use it for revenue, products, categories, sellers and freight.",
        "columns": {
            "order_id": "repeats when an order has several items: count orders with count(DISTINCT order_id)",
            "product_id": "products have no name, only this code and the category",
            "customer_unique_id": "the person who bought",
            "month": "first day of the month of purchase",
            "customer_city": "lowercase, without accents",
            "seller_city": "lowercase, without accents",
            "price": "price of the item in R$, without freight",
            "freight_value": "shipping cost of the item in R$",
            "delivery_days": "days from purchase to delivery of the whole order, repeated on each of its items",
            "is_late": "1 if the whole order arrived after the estimated date, repeated on each of its items",
            "review_score": "rating of the whole order, repeated on each of its items",
        },
    },
    "v_orders": {
        "about": "one row per order. Use it for deliveries, delays, ratings, order value and customers.",
        "columns": {
            "customer_unique_id": "the person who bought",
            "month": "first day of the month of purchase",
            "customer_city": "lowercase, without accents",
            "items": "number of items in the order",
            "order_value": "total price of the items in R$, without freight",
            "delivery_days": "days from purchase to delivery, NULL if not delivered",
            "delay_days": "days after the estimated date, negative = early, NULL if not delivered",
            "is_late": "1 = delivered after the estimated date, 0 = on time, NULL if not delivered",
            "review_score": "rating from 1 to 5, NULL if there is no review",
        },
    },
    "v_payments": {
        "about": "one row per payment; an order can have several. Use it only for payment methods and installments.",
        "columns": {"payment_value": "amount in R$, with freight"},
    },
    "v_reviews": {
        "about": "one row per review, with its text. Use it only for reviews and what customers write.",
        "columns": {
            "comment_title": "in Portuguese, often NULL",
            "comment_message": "in Portuguese, NULL when the customer wrote nothing",
            "delivery": "outcome of the order",
        },
    },
    "v_all_orders": {
        "about": "one row per order of any status. The only view with canceled and unavailable orders: "
                 "use it only for questions about the order status or cancellations.",
        "columns": {},
    },
}

RULES = [
    f"Today is DATE '{TODAY}', the last full month of data. Never use current_date or now(). "
    f"'Last month' is month = DATE '2018-08-01'.",
    "Number of orders: count(*) in v_orders and v_all_orders, but count(DISTINCT order_id) in v_items, "
    "v_payments and v_reviews, where an order can have several rows.",
    "Revenue, sales, turnover: sum(price) from v_items. Never sum payment_value for revenue.",
    "Average order value: avg(order_value) from v_orders.",
    "Best-selling: the highest count(*) in v_items (number of items sold), not revenue.",
    "Delivery time, how long customers wait, slow or fast deliveries: avg(delivery_days) from v_orders.",
    "Late deliveries (%): 100 * avg(is_late) from v_orders. Number of late orders: sum(is_late).",
    "Ratings and deliveries by state, city or month: from v_orders. Ratings and deliveries by category, product or "
    "seller: first SELECT DISTINCT order_id, the group and review_score (or is_late) from v_items, then average.",
    "Negative review: review_score <= 2. Positive review: review_score >= 4.",
    "Canceled orders: order_status IN ('canceled', 'unavailable') in v_all_orders. "
    "The other views already leave them out, so they need no filter on the status.",
    "Customers are people: SELECT count(DISTINCT customer_unique_id) FROM v_orders. "
    "Returning, repeat or loyal customers bought on 2 or more different days: "
    "GROUP BY customer_unique_id HAVING count(DISTINCT purchase_date) >= 2, then count the groups.",
    "Percentage of rows with a condition: 100.0 * count(*) FILTER (WHERE condition) / count(*), "
    "without the condition in the WHERE of the query, which would always give 100. "
    "No GROUP BY, no HAVING and no join when the question asks for one number.",
    "Only when you rank groups by an average or a percentage: keep the groups with at least 50 orders "
    "(HAVING count(*) >= 50) and show the number of orders. Never use HAVING to rank by a count or a sum.",
    "A state or a city without other words is the customer's one, not the seller's.",
]

# Solved examples. The assistant gets the ones most similar to the question, so keep them varied.
# Never add a question of tests/evaluate_text2sql.py here: the evaluation would no longer mean anything.
EXAMPLES = [
    {"en": "How many orders were placed in 2017?",
     "it": "Quanti ordini sono stati fatti nel 2017?",
     "sql": "SELECT count(*) AS orders\nFROM v_orders\nWHERE year = 2017;"},
    {"en": "Show the monthly revenue in 2018",
     "it": "Mostra il fatturato mese per mese nel 2018",
     "sql": "SELECT month, sum(price) AS revenue\nFROM v_items\nWHERE year = 2018\nGROUP BY month\nORDER BY month;"},
    {"en": "What are the 10 categories with the highest revenue?",
     "it": "Quali sono le 10 categorie con il fatturato più alto?",
     "sql": "SELECT category, sum(price) AS revenue\nFROM v_items\nGROUP BY category\nORDER BY revenue DESC\nLIMIT 10;"},
    {"en": "Which month of 2017 had the most orders?",
     "it": "Quale mese del 2017 ha avuto più ordini?",
     "sql": "SELECT month, count(*) AS orders\nFROM v_orders\nWHERE year = 2017\nGROUP BY month\n"
            "ORDER BY orders DESC\nLIMIT 1;"},
    {"en": "Which states have the slowest deliveries?",
     "it": "In quali stati le consegne sono più lente?",
     "sql": "SELECT customer_state, avg(delivery_days) AS avg_delivery_days, count(*) AS delivered_orders\n"
            "FROM v_orders\nWHERE delivery_days IS NOT NULL\nGROUP BY customer_state\nHAVING count(*) >= 50\n"
            "ORDER BY avg_delivery_days DESC\nLIMIT 10;"},
    {"en": "What percentage of the deliveries to Rio de Janeiro were late?",
     "it": "Che percentuale delle consegne a Rio de Janeiro è arrivata in ritardo?",
     "sql": "SELECT 100 * avg(is_late) AS late_pct, count(is_late) AS delivered_orders\nFROM v_orders\n"
            "WHERE customer_state = 'RJ';"},
    {"en": "Which categories have the best rating?",
     "it": "Quali categorie hanno la valutazione migliore?",
     "sql": "SELECT category, avg(review_score) AS avg_rating, count(*) AS rated_orders\n"
            "FROM (SELECT DISTINCT order_id, category, review_score FROM v_items WHERE review_score IS NOT NULL)\n"
            "GROUP BY category\nHAVING count(*) >= 50\nORDER BY avg_rating DESC\nLIMIT 10;"},
    {"en": "What is the average rating of the category perfumery?",
     "it": "Qual è la valutazione media della categoria profumeria?",
     "sql": "SELECT avg(review_score) AS avg_rating, count(*) AS rated_orders\n"
            "FROM (SELECT DISTINCT order_id, review_score FROM v_items\n"
            "      WHERE category = 'perfumery' AND review_score IS NOT NULL);"},
    {"en": "Which sellers have the highest percentage of late deliveries?",
     "it": "Quali venditori hanno la percentuale più alta di consegne in ritardo?",
     "sql": "SELECT seller_id, 100 * avg(is_late) AS late_pct, count(*) AS delivered_orders\n"
            "FROM (SELECT DISTINCT order_id, seller_id, is_late FROM v_items WHERE is_late IS NOT NULL)\n"
            "GROUP BY seller_id\nHAVING count(*) >= 50\nORDER BY late_pct DESC\nLIMIT 10;"},
    {"en": "Do late orders get worse ratings than the ones on time?",
     "it": "Gli ordini in ritardo ricevono valutazioni peggiori di quelli puntuali?",
     "sql": "SELECT CASE WHEN is_late = 1 THEN 'late' ELSE 'on time' END AS arrival,\n"
            "       avg(review_score) AS avg_rating, count(*) AS rated_orders\nFROM v_orders\n"
            "WHERE is_late IS NOT NULL AND review_score IS NOT NULL\nGROUP BY arrival\nORDER BY arrival;"},
    {"en": "How many orders were canceled in 2018?",
     "it": "Quanti ordini sono stati annullati nel 2018?",
     "sql": "SELECT count(*) AS canceled_orders\nFROM v_all_orders\n"
            "WHERE order_status IN ('canceled', 'unavailable') AND year = 2018;"},
    {"en": "In which states do customers cancel most often?",
     "it": "In quali stati si annullano più spesso gli ordini?",
     "sql": "SELECT customer_state,\n"
            "       100.0 * count(*) FILTER (WHERE order_status IN ('canceled', 'unavailable')) / count(*) "
            "AS canceled_pct,\n       count(*) AS orders\nFROM v_all_orders\nGROUP BY customer_state\n"
            "HAVING count(*) >= 50\nORDER BY canceled_pct DESC\nLIMIT 10;"},
    {"en": "How are payments split between the payment methods?",
     "it": "Come si dividono i pagamenti tra i metodi di pagamento?",
     "sql": "SELECT payment_type, count(*) AS payments,\n"
            "       100.0 * count(*) / sum(count(*)) OVER () AS payments_pct\nFROM v_payments\n"
            "GROUP BY payment_type\nORDER BY payments DESC;"},
    {"en": "What is the repeat purchase rate?",
     "it": "Qual è il tasso di riacquisto?",
     "sql": "SELECT 100.0 * count(*) FILTER (WHERE days >= 2) / count(*) AS repeat_rate_pct, count(*) AS all_customers\n"
            "FROM (SELECT customer_unique_id, count(DISTINCT purchase_date) AS days\n"
            "      FROM v_orders GROUP BY customer_unique_id);"},
    {"en": "How many customers ordered 3 or more times?",
     "it": "Quanti clienti hanno fatto 3 o più ordini?",
     "sql": "SELECT count(*) AS customers\nFROM (SELECT customer_unique_id FROM v_orders\n"
            "      GROUP BY customer_unique_id HAVING count(*) >= 3);"},
    {"en": "What percentage of the orders is worth more than R$ 500?",
     "it": "Che percentuale degli ordini vale più di 500 R$?",
     "sql": "SELECT 100.0 * count(*) FILTER (WHERE order_value > 500) / count(*) AS orders_pct\nFROM v_orders;"},
    {"en": "How many orders arrived at least 5 days early?",
     "it": "Quanti ordini sono arrivati con almeno 5 giorni di anticipo?",
     "sql": "SELECT count(*) AS early_orders\nFROM v_orders\nWHERE delay_days <= -5;"},
    {"en": "Which customers spent the most?",
     "it": "Quali clienti hanno speso di più?",
     "sql": "SELECT customer_unique_id, sum(order_value) AS spent, count(*) AS orders\nFROM v_orders\n"
            "GROUP BY customer_unique_id\nORDER BY spent DESC\nLIMIT 10;"},
    {"en": "What are the best-selling products of the category toys?",
     "it": "Quali sono i prodotti più venduti della categoria giocattoli?",
     "sql": "SELECT product_id, count(*) AS items_sold, sum(price) AS revenue\nFROM v_items\n"
            "WHERE category = 'toys'\nGROUP BY product_id\nORDER BY items_sold DESC\nLIMIT 10;"},
    {"en": "Which categories sold the most items in Pernambuco?",
     "it": "Quali categorie hanno venduto più articoli in Pernambuco?",
     "sql": "SELECT category, count(*) AS items_sold\nFROM v_items\nWHERE customer_state = 'PE'\n"
            "GROUP BY category\nORDER BY items_sold DESC\nLIMIT 10;"},
    {"en": "Which sellers have the highest revenue?",
     "it": "Quali venditori hanno il fatturato più alto?",
     "sql": "SELECT seller_id, seller_state, sum(price) AS revenue, count(DISTINCT order_id) AS orders\n"
            "FROM v_items\nGROUP BY seller_id, seller_state\nORDER BY revenue DESC\nLIMIT 10;"},
    {"en": "How many sellers are there in each state?",
     "it": "Quanti venditori ci sono in ogni stato?",
     "sql": "SELECT seller_state, count(DISTINCT seller_id) AS sellers\nFROM v_items\nGROUP BY seller_state\n"
            "ORDER BY sellers DESC;"},
    {"en": "Which cities of Minas Gerais buy the most?",
     "it": "Quali città di Minas Gerais comprano di più?",
     "sql": "SELECT customer_city, count(*) AS orders, sum(order_value) AS revenue\nFROM v_orders\n"
            "WHERE customer_state = 'MG'\nGROUP BY customer_city\nORDER BY orders DESC\nLIMIT 10;"},
    {"en": "At what time of the week do people buy: which days have the highest average order value?",
     "it": "In quali giorni della settimana il valore medio dell'ordine è più alto?",
     "sql": "SELECT dayname(purchase_date) AS weekday, avg(order_value) AS avg_order_value, count(*) AS orders\n"
            "FROM v_orders\nGROUP BY weekday\nORDER BY avg_order_value DESC;"},
    {"en": "Compare the freight paid in 2017 and in 2018",
     "it": "Confronta la spedizione pagata nel 2017 e nel 2018",
     "sql": "SELECT year, avg(freight_value) AS avg_freight, sum(freight_value) AS total_freight\nFROM v_items\n"
            "WHERE year IN (2017, 2018)\nGROUP BY year\nORDER BY year;"},
    {"en": "What do customers write in the negative reviews of the category baby?",
     "it": "Che cosa scrivono i clienti nelle recensioni negative della categoria neonati?",
     "sql": "SELECT review_score, comment_message\nFROM v_reviews\n"
            "WHERE review_score <= 2 AND comment_message IS NOT NULL\n"
            "  AND order_id IN (SELECT order_id FROM v_items WHERE category = 'baby')\nLIMIT 15;"},
    {"en": "For each state, what is the category with the highest revenue?",
     "it": "Per ogni stato, qual è la categoria con il fatturato più alto?",
     "sql": "SELECT customer_state, category, sum(price) AS revenue\nFROM v_items\n"
            "GROUP BY customer_state, category\n"
            "QUALIFY row_number() OVER (PARTITION BY customer_state ORDER BY sum(price) DESC) = 1\n"
            "ORDER BY revenue DESC;"},
    {"en": "Which orders have more than 15 items?",
     "it": "Quali ordini hanno più di 15 articoli?",
     "sql": "SELECT order_id, items, order_value\nFROM v_orders\nWHERE items > 15\nORDER BY items DESC;"},
    {"en": "How old are our customers?",
     "it": "Quanti anni hanno i nostri clienti?",
     "sql": "CLARIFICATION: the database has no data about the age of the customers.",
     "sql_it": "CLARIFICATION: il database non contiene l'età dei clienti."},
    {"en": "What is the profit margin of each category?",
     "it": "Qual è il margine di profitto di ogni categoria?",
     "sql": "CLARIFICATION: the database has prices and freight, but no costs, so it has no margins.",
     "sql_it": "CLARIFICATION: il database contiene prezzi e spedizioni ma non i costi, quindi non i margini."},
]
