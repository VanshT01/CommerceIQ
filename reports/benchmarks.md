# Performance Benchmarks

_Measured 2026-12-09T06:29:41 UTC by `python -m scripts.benchmarks`._ Hardware: Apple M2, 8.0 GB RAM, 8 CPUs; macOS-15.6.1-arm64-arm-64bit; PostgreSQL 16.16 in Docker; Python 3.11.13.

Numbers vary run to run. They show relative effects on this laptop and are not production SLAs.

## 1. Query latency before and after indexes (median of 5 EXPLAIN ANALYZE runs, warm cache)

| Query | Unindexed (ms) | Indexed (ms) | Speed-up | Indexed plan |
|---|---:|---:|---:|---|
| Customer order history (point lookup on customer_unique_id) | 9.93 | 0.03 | 310.2x | Sort → Bitmap Heap Scan on fact_orders → Bitmap Index Scan using 3c169d30… |
| One week of orders (range scan on purchased_at) | 13.21 | 0.85 | 15.5x | Aggregate → Bitmap Heap Scan on fact_orders → Bitmap Index Scan using 34abc6df… |
| State x month slice (composite index customer_state, purchase_month) | 13.80 | 0.18 | 77.5x | Aggregate → Sort → Bitmap Heap Scan on fact_orders → Bitmap Index Scan using 54f63d98… |
| Seller drill-down (items by seller_id) | 8.22 | 0.80 | 10.3x | Aggregate → Bitmap Heap Scan on fact_order_items → Bitmap Index Scan using fa2248b8… |
| Full-month aggregate (planner should prefer a scan either way) | 25.52 | 24.27 | 1.1x | Aggregate → Seq Scan on fact_orders |

Selective predicates (point lookups, short ranges, filtered drill-downs) gain the most from indexes. Whole-table aggregates do not benefit: Postgres still scans every row, so those indexes would only add write cost. This is why only filter and join columns used by the dashboard and marts are indexed.

## 2. Bulk loading

| Method | Rows | Seconds | Rows/second |
|---|---:|---:|---:|
| executemany INSERT | 20,000 | 2.554 | 7,830 |
| COPY FROM STDIN | 20,000 | 0.077 | 260,888 |

The ingestion layer uses COPY into a temporary table followed by a set-based upsert.

## 3. CSV vs Parquet

| Source | CSV MB | Parquet MB | Size ratio | CSV read s | Parquet read s |
|---|---:|---:|---:|---:|---:|
| customers | 9.03 | 7.62 | 1.2x | 0.096 | 0.12 |
| geolocation | 61.27 | 21.3 | 2.9x | 0.685 | 0.17 |
| orders | 17.65 | 10.99 | 1.6x | 0.185 | 0.022 |
| order_items | 15.44 | 7.12 | 2.2x | 0.155 | 0.029 |
| order_payments | 5.78 | 4.46 | 1.3x | 0.059 | 0.014 |
| order_reviews | 14.45 | 10.11 | 1.4x | 0.191 | 0.032 |
| products | 2.38 | 1.61 | 1.5x | 0.027 | 0.007 |
| sellers | 0.17 | 0.15 | 1.1x | 0.003 | 0.002 |
| category_translation | 0.0 | 0.01 | 0.5x | 0.001 | 0.001 |
| **Total** | 126.2 | 63.4 | 2.0x | | |

## 4. Dashboard data access

| Step | Seconds |
|---|---:|
| Warehouse query: order explorer (99k orders, pseudonymised) | 1.152 |
| Demo Parquet read of the same dataset | 0.028 |
| Filter + monthly aggregate on cached in-memory frame (what a cached rerun does) | 0.0134 |

Streamlit `st.cache_data` keeps the loaded frame in memory, so changing a filter only pays the last row's cost, not the warehouse query. The public demo reads Parquet and needs no database.
