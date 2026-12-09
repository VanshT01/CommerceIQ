# Warehouse Design

## Layers and schemas

| Schema | Built by | Materialisation | Purpose |
|---|---|---|---|
| `raw` | `ingestion/load_postgres.py` | tables | Source-faithful copy plus lineage columns (`_source_file`, `_source_checksum`, `_pipeline_run_id`, `_loaded_at`, `_source_row_number`) |
| `staging` | dbt `models/staging` | views | Renamed, typed, trimmed; one model per source; review records deduplicated to (review_id, order_id) |
| `intermediate` | dbt `models/intermediate` | views / tables | Order-grain rollups (items, payments, reviews, delivery), enriched orders, customer order history, zip-prefix centroids |
| `warehouse` | dbt `models/dimensions`, `models/facts` | tables (facts incremental) | Star schema with PK/FK/CHECK constraints and indexes |
| `analytics` | dbt `models/marts` | tables | 13 business-ready marts consumed by BI, analytics and the app |
| `audit` | `warehouse/init.sql` | tables | Pipeline runs, file ingestion audit, quarantined records, dbt results |

## Star schema

```mermaid
erDiagram
  dim_customers ||--o{ fact_orders : "customer_unique_id"
  dim_date ||--o{ fact_orders : "purchase_date_key"
  fact_orders ||--|{ fact_order_items : "order_id"
  fact_orders ||--o{ fact_payments : "order_id"
  fact_orders ||--o{ fact_reviews : "order_id"
  dim_products ||--o{ fact_order_items : "product_id"
  dim_sellers ||--o{ fact_order_items : "seller_id"
  dim_date ||--o{ fact_order_items : "purchase_date_key"
  dim_geography ||--o{ fact_orders : "customer_zip_code_prefix"
  dim_date ||--o{ fact_payments : "purchase_date_key"

  fact_orders {
    text order_id PK
    text customer_unique_id FK
    int purchase_date_key FK
    text order_status
    bool is_valid_sale
    numeric items_value
    numeric freight_value
    numeric order_gmv
    numeric payment_total
    text delivery_status
    numeric delivery_days
    numeric promised_days
    int review_score
  }
  fact_order_items {
    text order_id PK
    int order_item_id PK
    text product_id FK
    text seller_id FK
    numeric price
    numeric freight_value
    numeric item_gmv
  }
  fact_payments {
    text order_id PK
    int payment_sequential PK
    text payment_type
    int payment_installments
    numeric payment_value
  }
  fact_reviews {
    text review_id PK
    text order_id PK
    int review_score
    bool is_order_primary_review
  }
  dim_customers {
    text customer_unique_id PK
    text customer_state
    text customer_region
    timestamp first_purchase_at
    int lifetime_valid_orders
    numeric lifetime_gmv
  }
  dim_products {
    text product_id PK
    text category_name
    numeric weight_g
    text weight_class
  }
  dim_sellers {
    text seller_id PK
    text seller_state
  }
  dim_date {
    int date_key PK
    date calendar_date
    bool is_national_holiday
    bool is_commercial_event
  }
  dim_geography {
    text zip_code_prefix PK
    text state_code
    numeric latitude
    numeric longitude
  }
```

## Grain

| Table | Grain | Notes |
|---|---|---|
| `fact_orders` | one row per order (99,441 in source) | Item, payment and review totals are pre-aggregated before joining, so there is no fan-out |
| `fact_order_items` | one row per order line | `item_gmv = price + freight_value` |
| `fact_payments` | one row per payment record | Vouchers and split payments produce several rows per order |
| `fact_reviews` | one row per (review_id, order_id) | `is_order_primary_review` marks the latest-answered review per order |
| `dim_customers` | one row per **person** (`customer_unique_id`) | Olist's `customer_id` is per order and is never used to count customers |
| `dim_geography` | one row per zip-code prefix | Median lat/lng of the geolocation points; only used for state-level output and distance features |

## Constraints and indexes

Constraints are created by dbt post-hook macros (`macros/constraints.sql`):
- PRIMARY KEY on every dim and fact. Auto-named, so dbt's swap-in rebuild never collides with the backup table.
- FOREIGN KEYs from facts to dims and from child facts to `fact_orders` (10 in total, all enforced), `DEFERRABLE INITIALLY DEFERRED`. Incremental delete+insert on `fact_orders`
  can then run in one transaction while `fact_payments` still references it.
- CHECK constraints: non-negative money, review score 1-5.

Indexes (`indexes` config) cover the dashboard and mart access paths: customer lookup, purchase timestamp/date
key, (customer_state, purchase_month), seller_id, product_id, category and state columns. Measured before/after
effects are in `reports/benchmarks.md`. Indexes that a full-table aggregate cannot use were not added.

## Incremental strategy

`fact_orders` and `fact_order_items` use `incremental_strategy='delete+insert'` keyed on the order. Each run
reprocesses orders purchased within `incremental_lookback_days` (45) of the current maximum, which catches
late-arriving delivery dates and reviews. `scripts/incremental_demo.py` replays the data in three chronological
batches using `--vars batch_end_date` and checks that the result equals a full refresh. The output is in
`reports/incremental_demo.md`.

## Lineage

`make dbt-docs`, then `dbt docs serve --project-dir dbt_commerceiq --profiles-dir dbt_commerceiq`. A static
lineage view is in `docs/images/dbt_lineage.png` when generated.
