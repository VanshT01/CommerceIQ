# Architecture

CommerceIQ is a batch analytics platform with these layers: source files, validated Parquet, a PostgreSQL
star-schema warehouse modelled with dbt, analytics/ML jobs, and three consumers (Streamlit, Tableau extracts,
Excel). Airflow orchestrates it, and so does an equivalent local runner. Both execute the same step
definitions (`orchestration/dags/pipeline_steps.py`).

```mermaid
flowchart LR
  subgraph Source
    K[Kaggle: olistbr/brazilian-ecommerce<br/>9 CSV files] -->|kagglehub or OLIST_SOURCE_DIR| R[data/raw/olist<br/>+ _manifest.json sha256]
  end
  subgraph Ingestion [ingestion/ - Python]
    R --> V[validate_sources<br/>schema, types, domain rules,<br/>keys, FKs, profiling]
    V -->|rejected rows + reason| Q[data/quarantine<br/>audit.quarantine_records]
    V --> P[data/processed/*.parquet<br/>snappy + manifest]
    P --> L[load_postgres<br/>COPY -> temp -> upsert<br/>one txn per source]
  end
  subgraph Warehouse [PostgreSQL 16 - dbt Core]
    L --> RAW[(raw.*)]
    RAW --> STG[staging views<br/>typing, renames, dedup]
    STG --> INT[intermediate<br/>order grain enrichment,<br/>customer history]
    INT --> DIM[warehouse.dim_*]
    INT --> FCT[warehouse.fact_*<br/>incremental]
    DIM & FCT --> MART[(analytics.mart_* x13)]
    L -.-> AUD[(audit.*<br/>runs, files, dbt results)]
  end
  subgraph Consumers
    MART --> AN[analytics/ - pandas, SciPy,<br/>statsmodels, sklearn]
    FCT --> ML[ml/ - late-delivery classifier,<br/>demand forecaster]
    AN & ML --> OUT[data/exports/analytics<br/>ml/artifacts, reports/]
    MART & OUT --> ST[Streamlit app<br/>postgres or demo backend]
    MART --> TB[bi/exports/tableau CSV]
    MART --> XL[bi/exports/*.xlsx]
    MART & OUT --> DEMO[data/demo - pseudonymised,<br/>aggregated Parquet]
    DEMO --> ST
  end
  AF[Airflow 3 DAG / scripts.run_pipeline] -. orchestrates .-> V & L & STG & AN & ML & TB
```

## Design decisions

| Decision | Why | Trade-off |
|---|---|---|
| Read every CSV column as text, then convert explicitly | Conversion failures become visible, quarantinable rows instead of silent NaNs | Slower than typed `read_csv`; fine at about 1.5M rows |
| Quarantine with a 1% blocking threshold | A handful of bad rows should not stop the business, but a broken extract should | The threshold is a policy choice, documented in `validate_sources.MAX_REJECT_FRACTION` |
| COPY into a temp table, then `INSERT … ON CONFLICT … WHERE IS DISTINCT FROM`, then an anti-join delete | Idempotent, set-based and transactional. Reruns write nothing (verified: 0/0/0 on a forced resync) | Full-snapshot sync per file. True CDC would need source change timestamps, which Olist does not have |
| Checksum skip at file level | Unchanged sources are not reloaded at all | Needs `--force` to repair a manually edited raw table |
| dbt layers: staging views → intermediate → dims/facts tables → marts | Clear contracts, testable grain at every step, lineage in dbt docs | More models than a notebook. This is deliberate |
| `fact_orders` / `fact_order_items` incremental (delete+insert, 45-day lookback) | Late-arriving status changes (delivery, review) inside the lookback are reprocessed | Changes older than 45 days need `--full-refresh` (documented) |
| Order-grain facts built from pre-aggregated item/payment/review CTEs | Prevents join fan-out. Guarded by the singular test `assert_order_gmv_equals_item_sum` | Extra intermediate models |
| Postgres PK/FK/CHECK constraints added by dbt post-hooks (FKs `DEFERRABLE`) | The database enforces integrity as well as tests. Incremental delete+insert stays valid inside one transaction | Postgres-specific; the macros no-op on other adapters |
| Two dashboard backends (`postgres`, `demo`) | Full local experience, plus a public demo with no database and no personal data | The demo must be rebuilt (`make demo-data`) after the pipeline runs |
| Airflow runs steps in an isolated venv inside its image | Airflow pins its own SQLAlchemy/pandas; the project needs newer versions | Larger image (about 4.5 GB) |

## Runtime topology (local)

| Component | Where | Port |
|---|---|---|
| PostgreSQL 16 warehouse (+ Airflow metadata DB) | `docker compose` service `warehouse` | 5433 |
| Airflow 3 standalone (scheduler, API server, DAG processor) | service `airflow` (profile `airflow`) | 8080 |
| Streamlit dashboard | local `make dashboard` or service `dashboard` | 8501 |

## Data volumes (real dataset)

See `reports/data_quality_report.md` (generated). In short: 9 files, about 1.55M rows. The largest is geolocation
(about 1.0M rows, no natural key). Measured Parquet vs CSV size and read time are in `reports/benchmarks.md`.
