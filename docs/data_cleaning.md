# Data cleaning decisions

Each rule below is also a comment in `src/etl.py`. The CSV files are never changed.

## Orders

| Decision | Reason |
|---|---|
| Keep all 99,441 orders, including canceled ones | Nothing is lost. Queries filter on `order_status` when they need to. |
| Store `order_status` in both fact tables | 775 orders have no items, mostly unavailable or canceled. They exist only in `fact_payments`, so it needs the status too. |
| Parse all date columns to datetime | Text cannot be subtracted or compared reliably. |
| An order counts as delivered only with status `delivered` **and** a delivery date | 8 delivered orders have no date, and 6 canceled orders have one. |
| `delivery_days`, `delay_days` and `is_late` are NULL when the order was not delivered | A 0 would look like a same-day or on-time delivery and distort the averages. |
| `delivery_days` is the number of calendar days from purchase to delivery | It is easy to explain and consistent with `is_late`. |
| `delay_days` is the delivery date minus the estimated date | Negative means early. It is needed to compare the size of the delay with the review score. |
| `is_late` compares dates, not times | The estimated date is stored as midnight. Comparing times would count 7,826 late orders instead of 6,534, including those that arrived on the promised day. |

## Reviews

| Decision | Reason |
|---|---|
| Use the average score when an order has several reviews | 547 orders have 2 or 3 reviews. Joining them directly would duplicate items and inflate sales. |
| `review_score` is NULL when the order has no review | A missing review is not a bad score. This affects 942 items. |
| Keep every review, with its text, in `fact_reviews` | The AI analyst reads what customers wrote. Texts stay in Portuguese; blank comments become NULL. |

## Products

| Decision | Reason |
|---|---|
| `category_en` is `unknown` when the category is missing or not translated | It keeps 623 products in the sales totals: 610 have no category and 13 have no translation. |
| `category_pt` keeps the original value | The 13 untranslated products (`pc_gamer` and `portateis_cozinha_e_preparadores_de_alimentos`) can still be identified. |
| Remove the hidden BOM character from the translation file | Otherwise the first column name is wrong and the join can fail. |

## Customers and sellers

| Decision | Reason |
|---|---|
| One row per `customer_id`, and keep `customer_unique_id` | `customer_id` is new for every order. Only `customer_unique_id` shows repeat customers (96,096 people). |
| City names are lowercase and stripped, state codes are uppercase | The same place is always written the same way. The source was already clean in this respect. |
| Zip prefixes are stored as text | As numbers they would lose their leading zeros (`01151` would become `1151`). |
| About 20 unusual seller cities are left as they are | Examples: `sao paulo / sao paulo` and an email address. Correcting them would mean guessing, and the state is available for analysis. |

## Structure

| Decision | Reason |
|---|---|
| Items and payments are separate fact tables | They have different grains. Joining them directly overstates sales by R$ 617K (4.5%). |
| Every join is checked to keep the same number of fact rows | A duplicated key would silently inflate the totals. |
| `dim_date` covers 2016-09-04 to 2020-04-09 without gaps | This is the full range of dates in the order, item and review files. The last date is a shipping limit, not a purchase. |
| The geolocation file is not loaded | The star schema uses city and state, not coordinates. |
