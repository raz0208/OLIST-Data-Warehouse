# Olist data warehouse

A data warehouse for the [Olist Brazilian e-commerce dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) (about 100,000 orders, 2016 to 2018).

The project has four parts:
- **ETL in Python:** loads the 9 CSV files into a DuckDB star schema and checks the result against the CSVs.
- **SQL queries:** answer five management questions on sales, territory, deliveries, satisfaction, and customers and payments.
- **Streamlit dashboard:** shows those answers with filters.
- **AI analyst and prediction:** a local language model diagnoses problems, and a small model predicts late deliveries.

## Prerequisites

- **Python 3.12.** The project was tested with 3.12.5.
- **Internet access** for the first run, which downloads the dataset from Kaggle (about 45 MB).
- **Ollama (optional):** needed only for the AI analyst tab. Install it from [ollama.com](https://ollama.com), then download the model, about 2 GB:
  ```
  ollama pull qwen2.5:3b
  ```
  The model runs on the processor, so no graphics card is needed. 8 GB of RAM is enough, and an answer takes about a minute.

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

**3. Open the dashboard**
```
streamlit run src/app.py
```
The dashboard opens at http://localhost:8501. To use the AI analyst tab, keep Ollama running.

**4. Open the data quality report (optional)**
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
src/analyst.py          AI analyst: data for the prompts, and the Ollama call
src/predict.py          late-delivery prediction model
src/eda.py              data quality checks on the raw CSVs
src/dashboard.py        data quality report
tests/test_queries.py   checks each query against pandas
docs/data_cleaning.md   cleaning decisions
```

## Troubleshooting

- **"The warehouse is not ready" in the dashboard:** run `python src/run.py` first.
- **The ETL cannot open `olist_dwh.duckdb`:** another program has the file open, such as a DuckDB client. Close it and run the ETL again.
- **The AI analyst tab says Ollama is not running:** start the Ollama app, then reload the page.
- **The Kaggle download asks you to sign in:** follow the instructions it prints, or download the dataset from Kaggle by hand and unzip the CSV files into `data/`.
