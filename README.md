# Olist Data Warehouse

A data warehouse for the [Olist Brazilian e-commerce dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) (about 100,000 orders, 2016 to 2018).

The project has four parts:
- **ETL in Python:** loads the 9 CSV files into a DuckDB star schema and checks the result against the CSVs.
- **SQL queries:** answer five management questions on sales, territory, deliveries, satisfaction, and customers and payments.
- **Streamlit dashboard:** shows those answers with filters.
- **AI analyst (text-to-SQL) and prediction:** ask a question in English or Italian, and a local language model writes the SQL query that answers it. A small model also predicts late deliveries.

## Prerequisites

- **Python 3.12.** The project was tested with 3.12.5.
- **Internet access** for the first run, which downloads the dataset from Kaggle (about 45 MB).
- **Ollama (optional):** needed only for the AI analyst tab. Install it from [ollama.com](https://ollama.com), then download the model, about 2 GB:
  ```
  ollama pull qwen2.5:3b
  ```
  The model runs on the processor, so no graphics card is needed. 8 GB of RAM is enough. The first question takes about a minute, the next ones 10 to 20 seconds.

## Installation

From the project folder:

**Windows (PowerShell)**
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**macOS / Linux**
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Running the project

Run every command from the project folder, with the virtual environment active.

**1. Download the data and build the warehouse**
```
python src/run.py
```
This downloads the CSV files into `data/`, builds `olist_dwh.duckdb`, and prints the reconciliation report. All 27 checks should say `OK`. The report is also saved to `reconciliation_report.txt`.

The two steps can also run separately: `python dataset.py` downloads the data, and `python src/etl.py` builds the warehouse. The ETL is safe to run again: it rebuilds every table.

**2. Test the queries (optional)**
```
python tests/test_queries.py
```
This checks each query in `sql/queries.sql` against the same figures calculated with pandas straight from the CSV files.

**3. Test the text-to-SQL assistant (optional)**
```
python tests/test_text2sql.py
python tests/evaluate_text2sql.py
```
The first command checks the safety rules and the examples, without the language model. The second asks the model 36 questions and counts how many answers are right. It needs Ollama and takes a few minutes.

**4. Open the dashboard**
```
streamlit run src/app.py
```
The dashboard opens at http://localhost:8501. To use the AI analyst tab, keep Ollama running.

**5. Open the data quality report (optional)**
```
streamlit run src/dashboard.py
```
This is the exploratory analysis of the raw files from the first phase of the project.

## Star schema

| Table | Grain (one row per…) | Rows |
|---|---|---|
| `fact_order_items` | ordered item | 112,650 |
| `fact_payments` | payment | 103,886 |
| `fact_reviews` | review | 99,224 |
| `dim_customers` | `customer_id` (one per order) | 99,441 |
| `dim_products` | product | 32,951 |
| `dim_sellers` | seller | 3,095 |
| `dim_date` | day, from 2016-09-04 to 2020-04-09 | 1,314 |

Every cleaning rule, with its reason, is listed in [docs/data_cleaning.md](docs/data_cleaning.md).

## How the AI analyst works

The model writes every query: no answer is prepared in advance.

```
question -> prompt -> model writes SQL -> check -> DuckDB runs it -> rows -> model explains them
                          ^                 |          |
                          +---- the error goes back ---+     (3 attempts at most)
```

1. **Prompt.** It holds the views of `sql/views.sql` with their real values (read from the warehouse), the business rules, and the 4 solved examples most similar to the question.
2. **Check.** DuckDB's own parser must find exactly one `SELECT`.
3. **Run.** The query runs on a read-only connection that cannot open files or change its settings, for 10 seconds and 500 rows at most.
4. **Explain.** The model gets the rows and answers in the language of the question. If the answer contains a number that is not in the rows, it is hidden. The query is always shown, so anyone can check it.

**To teach it something new,** edit `src/schema_card.py`: add a line to `RULES` for a concept (what is a "loyal" customer?), or a question with its query to `EXAMPLES`. Then run `tests/evaluate_text2sql.py` again.

**Accuracy:** `qwen2.5:3b` gets 31 of the 36 test questions right (86%). Expect a little less on new questions: it was 75% on 12 of them before the prompt was improved with their mistakes. A larger model should do better: choose it in the tab, and measure it with `python tests/evaluate_text2sql.py --model NAME`. A wrong query can still return a believable number, so read the query before using the answer for a decision.

## Project structure

```
dataset.py              downloads the dataset into data/
data/                   the 9 original CSV files (never modified)
sql/schema.sql          star schema (tables and keys)
sql/views.sql           flat views used by the queries
sql/queries.sql         the management queries
src/run.py              runs the download and the ETL
src/etl.py              extract, transform, load, reconcile
src/queries.py          runs the queries, with optional filters
src/app.py              management dashboard
src/text2sql.py         AI analyst: the model writes a query, this code checks and runs it
src/schema_card.py      what the model must know: columns, business rules, solved examples
src/italian.py          Italian version of the dashboard
src/predict.py          late-delivery prediction model
src/eda.py              data quality checks on the raw CSVs
src/dashboard.py        data quality report
tests/test_queries.py   checks each query against pandas
tests/test_text2sql.py  checks the safety rules and the examples of the AI analyst
tests/evaluate_text2sql.py  measures how often the AI analyst is right
docs/data_cleaning.md   cleaning decisions
```

## Troubleshooting

- **"The warehouse is not ready" in the dashboard:** run `python src/run.py` first.
- **The ETL cannot open `olist_dwh.duckdb`:** another program has the file open, such as a DuckDB client. Close it and run the ETL again.
- **The AI analyst tab says Ollama is not running:** start the Ollama app, then reload the page.
- **The AI analyst tab says the warehouse was built with an older version:** run `python src/etl.py`.
- **The Kaggle download asks you to sign in:** follow the instructions it prints, or download the dataset from Kaggle by hand and unzip the CSV files into `data/`.
