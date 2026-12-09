# Incremental Processing Demonstration

_Executed 2026-12-09 04:47 UTC by `python -m scripts.incremental_demo`._

The Olist data is static history; chronological batches are simulated with the dbt var `batch_end_date`. `fact_orders` and `fact_order_items` are incremental (`delete+insert`, look-back window `incremental_lookback_days`).

| Step | dbt seconds | fact_orders rows | distinct order_id | fact_order_items rows | item GMV (BRL) | high-water mark |
|---|---:|---:|---:|---:|---:|---|
| batch 1: full refresh, orders < 2017-07-01 | 9.1 | 14940 | 14940 | 16679 | 2414277.14 | 2017-06-30 23:20:08 |
| batch 2: incremental, orders < 2018-01-01 | 15.6 | 45430 | 45430 | 51234 | 7199855.64 | 2017-12-31 23:29:31 |
| batch 3: incremental, all orders | 17.1 | 99441 | 99441 | 112650 | 15843553.24 | 2018-10-17 17:30:18 |
| reference: full refresh, all orders | 6.2 | 99441 | 99441 | 112650 | 15843553.24 | 2018-10-17 17:30:18 |

**Incremental result identical to full refresh: YES** (compared fact_orders_rows, fact_orders_distinct, fact_items_rows, items_gmv).
