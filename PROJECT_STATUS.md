# CommerceIQ: Project Status

Every item marked **Verified** was executed in this workspace and its output inspected.
Machine: Apple M2, 8 GB RAM, 8 CPUs, macOS; Docker; PostgreSQL 16; Python 3.11.

| Milestone | Status | Evidence |
|---|---|---|
| M1 Environment & source data | Verified | Olist dataset downloaded with kagglehub; checksums in `data/raw/olist/_manifest.json` |
| M2 Ingestion & raw warehouse | Verified | 1,550,921 rows in 9 raw tables, 0 rejected; forced resync = 0 inserts/updates/deletes; rollback proven by an integration test |
| M3 dbt transformations | Verified | 39 models + 3 seeds; `dbt build` passes with 1 documented warning; incremental replay matches the full refresh (`reports/incremental_demo.md`) |
| M4 Orchestration | Verified | Airflow 3.3.2 DAG triggered 3 times: runs 1 and 3 succeeded (all 12 tasks); run 2 failed in training because of task-token expiry (diagnosed and fixed in compose); local runner `scripts.run_pipeline` succeeded natively in 148 s (all 10 steps, same model metrics) |
| M5 Business analytics | Verified | `analytics.run_all` → `data/exports/analytics/*`, 7 recommendations, figures in `reports/figures/` |
| M6 Statistical analysis | Verified | `reports/statistical_report.md` (H1-H3, power analysis) |
| M7 Predictive models | Verified | `reports/model_evaluation.md`; artifacts in `ml/artifacts/` (honest result: threshold does not beat no-action on test) |
| M8 Dashboard | Verified | 6 pages render on the warehouse and demo backends (browser check + 7 AppTest smoke tests); screenshots in `docs/images/`; Docker demo image built and served |
| M9 BI exports | Verified | 7 Tableau extracts + data dictionary, Excel workbook (7 sheets, formulas, charts), reports, demo dataset |
| M9b Cloud integrations | Implemented, **not executed** | S3 adapter unit-tested with botocore Stubber; Snowflake SQL + dbt target written; no cloud resources created |
| M10 Testing & optimisation | Verified | ruff clean; pytest 59 passed (44 unit, 8 integration, 7 smoke); synthetic-fixture pipeline + `dbt build` 208/208 in `commerceiq_test`; `reports/benchmarks.md` |
| M11 Documentation & deployment prep | Verified | README (generated metrics), `docs/*`, interview guide, resume bullets; deployment steps documented (nothing published) |

## Not done / needs the owner
- **Repository**: pushed to a **private** GitHub repo (VanshT01/CommerceIQ) on 2026-12-09 with the owner's approval. Not public.
- **Publishing**: no Streamlit Community Cloud app and no Tableau Public workbook. Each needs the owner's accounts and approval.
- **Cloud**: no AWS S3 bucket or Snowflake account was used (credentials and cost approval needed).
- **CI**: GitHub Actions run 48245964320 passed all 4 jobs (lint, unit tests, synthetic pipeline + dbt build + integration tests, dashboard smoke). Annotation: actions/checkout@v4 and setup-python@v5 target the deprecated Node 20.
- **Unit-test coverage** of Python modules is 23% by line. Most analytics and ML code reads the warehouse and is exercised by the pipeline runs and integration tests rather than unit tests.

## Decisions log
- Default warehouse PostgreSQL 16 in Docker on host port 5433 (a host Postgres already uses 5432).
- Airflow 3.3.2 runs pipeline steps in an isolated venv inside its image (dependency conflicts with SQLAlchemy 2 / dbt 1.10). `AIRFLOW__EXECUTION_API__JWT_EXPIRATION_TIME=3600` prevents slow tasks being SIGTERMed.
- Analysis window 2017-01-01..2018-08-31; unreliable months are detected automatically in `mart_monthly_revenue`.
- Reviews grain = (review_id, order_id); order-level satisfaction uses the latest answered review.
- Seller service metrics use single-seller orders only; sellers need at least 30 attributable delivered orders to be ranked.
- Published outputs use state-level geography and salted-hash pseudonymous keys (salt random per build, never stored).
- The late-delivery model is selected on validation only; the better-on-test HGB is reported but deliberately not chosen.

## Known data anomalies (kept and documented)
See `docs/data_quality.md`: 166 carrier-before-purchase, 23 delivered-before-carrier (dbt warning), 8 delivered without a date,
775 orders without items, 610 products without a category, non-unique review_id, 26% duplicate geolocation rows.
