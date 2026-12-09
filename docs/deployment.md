# Deployment

## 1. Local platform (verified)
```bash
make setup            # Python 3.11 venv + pinned deps + .env from .env.example
make db-up            # PostgreSQL 16 on localhost:5433 (docker compose)
make download         # kagglehub (needs Kaggle auth) or OLIST_SOURCE_DIR=/path/to/csvs
make pipeline         # ingest -> dbt build -> analytics -> models -> exports (same steps as the DAG)
make dashboard        # http://localhost:8501
```
`.env` holds local-only credentials for the Docker database. It is git-ignored; `.env.example` is the template.

## 2. Airflow (verified locally)
```bash
make airflow-up       # builds orchestration/Dockerfile.airflow, starts Airflow 3 standalone on :8080
make airflow-trigger
```
- UI: http://localhost:8080. Simple auth manager with all users admin, for **local development only**.
- The DAG `commerceiq_pipeline` runs one task per pipeline step (retries: 2, exponential back-off, per-step
  timeouts; a failure callback marks the run `failed` in `audit.pipeline_runs`).
- Logs: UI → DAG → run → task → Logs, or `docker compose exec airflow ls /opt/airflow/logs`.
- Troubleshooting:
  - *Task SIGTERMed after ~10 minutes, "Invalid auth token"*: the task-execution JWT expired on a slow machine.
    The compose file sets `AIRFLOW__EXECUTION_API__JWT_EXPIRATION_TIME=3600`. Recreate the container after changing it.
  - *DAG not listed*: `docker compose exec airflow airflow dags list-import-errors`.
  - *`psycopg2` / SQLAlchemy conflicts*: project code runs in `/opt/commerceiq-venv`, separate from Airflow's own environment.

## 3. Read-only public demo (prepared, not published)
The demo uses `COMMERCEIQ_DATA_BACKEND=demo` and reads `data/demo/` (aggregates, state-level geography,
pseudonymous keys; validated by `bi.demo_data.validate_demo_dataset`).

```bash
make demo-data
docker build -t commerceiq-dashboard . && docker run -p 8501:8501 commerceiq-dashboard
```

**Streamlit Community Cloud** (free; needs the owner's GitHub and Streamlit accounts):
1. `data/demo/` is committed (aggregates only, validated for identifying columns); push the repo.
2. New app → main file `dashboard/app.py`, Python 3.11, requirements file `dashboard/requirements.txt`.
3. Secrets: set `COMMERCEIQ_DATA_BACKEND = "demo"`. No database credentials are needed.

> Not done by this project: no repository was pushed and no app was published. Both need the owner's accounts and approval.

## 4. Optional cloud (implemented, not executed)
See `cloud/README.md`: S3 storage adapter (unit-tested with botocore Stubber) and Snowflake setup and load SQL plus a
dbt `snowflake` target. No AWS or Snowflake resources were created.
