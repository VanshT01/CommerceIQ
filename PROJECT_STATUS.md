# CommerceIQ — Project Status

Living progress log. Every item marked **Verified** was executed in this workspace and its output inspected.

| Milestone | Status | Evidence |
|---|---|---|
| M1 Environment & source data | Verified | Python 3.11 venv, Docker 28, Postgres 16 container; Olist dataset downloaded via KaggleHub (anonymous), checksums in `data/raw/olist/_manifest.json` |
| M2 Ingestion & warehouse | Verified | `python -m ingestion.pipeline run` loaded 1,550,921 raw rows / 9 tables, 0 rejected; forced re-sync = 0 inserts/updates/deletes |
| M3 dbt transformations | Verified | 39 models + 3 seeds, 160+ tests; `dbt build` PASS (1 documented warn); incremental demo matches full refresh |
| M4 Airflow orchestration | In progress | |
| M5 Business analytics | Pending | |
| M6 Statistical analysis | Pending | |
| M7 Predictive models | Pending | |
| M8 Dashboard | Pending | |
| M9 BI exports & cloud integrations | Pending | |
| M10 Testing & optimization | Pending | |
| M11 Documentation & deployment prep | Pending | |

## Decisions log
- Default warehouse: PostgreSQL 16 in Docker (host port 5433; host already runs a Postgres on 5432).
- Airflow 3.3.2 (latest stable patch line at build time) runs pipeline steps in an isolated venv inside the image, because Airflow's pinned dependencies conflict with SQLAlchemy 2 / dbt 1.10 used by the project.
- Analysis window 2017-01-01..2018-08-31: 2016 months are sparse (Nov-2016 has 0 orders) and Sep/Oct-2018 contain only 20 orders (16 placed in Sep, mostly canceled). Detected automatically in `mart_monthly_revenue`.
- Reviews grain = (review_id, order_id); order-level satisfaction uses the latest answered review.
- Seller service metrics use single-seller orders only (1,278 multi-seller orders excluded from attribution).

## Blockers / external requirements
- None so far. Snowflake, AWS and Tableau Public need user credentials/authorization (optional).
