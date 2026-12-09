# CommerceIQ - common workflows. Run `make help` for the list.
PY      ?= .venv/bin/python
DBT     ?= $(CURDIR)/.venv/bin/dbt
DBTARGS  = --project-dir dbt_commerceiq --profiles-dir dbt_commerceiq
export LOG_FORMAT ?= text

.DEFAULT_GOAL := help
.PHONY: help setup download db-up db-down ingest transform dbt-test dbt-docs analytics train exports demo-data \
        pipeline airflow-up airflow-trigger airflow-down dashboard dashboard-demo dashboard-docker test test-unit \
        test-integration test-fixture lint format benchmarks incremental-demo clean

help:  ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*## "}{printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}'

setup:  ## Create .venv and install pinned dependencies
	python3.11 -m venv .venv
	$(PY) -m pip install --upgrade pip
	$(PY) -m pip install -r requirements.txt -r requirements-dev.txt
	$(PY) -m pip install -e . --no-deps
	@test -f .env || cp .env.example .env

download:  ## Acquire the Olist dataset (kagglehub, or OLIST_SOURCE_DIR=<dir>)
	$(PY) -m ingestion.pipeline download

db-up:  ## Start the local PostgreSQL warehouse (Docker, host port 5433)
	docker compose up -d warehouse
	@until docker compose exec -T warehouse pg_isready -U commerceiq >/dev/null 2>&1; do sleep 1; done; echo "warehouse ready"

db-down:  ## Stop containers (data volume is kept)
	docker compose down

ingest:  ## Validate, profile, export Parquet and load the raw layer
	$(PY) -m ingestion.pipeline run

transform:  ## dbt seed + build (models and tests)
	cd dbt_commerceiq && $(DBT) seed --profiles-dir . && $(DBT) build --profiles-dir .

dbt-test:  ## dbt tests only
	$(DBT) test $(DBTARGS)

dbt-docs:  ## Generate dbt docs + lineage (serve with: dbt docs serve)
	$(DBT) docs generate $(DBTARGS)

analytics:  ## Business analytics, statistics, figures, recommendations
	$(PY) -m analytics.run_all

train:  ## Train and evaluate both ML models
	$(PY) -m ml.train --model all

exports:  ## Reports, Tableau extracts, Excel workbook, demo dataset
	$(PY) -m bi.build_exports

demo-data:  ## Rebuild only the read-only demo dataset (data/demo)
	$(PY) -c "from bi import demo_data; demo_data.build()"

pipeline:  ## Run the full pipeline locally without Airflow (same steps as the DAG)
	$(PY) -m scripts.run_pipeline

airflow-up:  ## Start Airflow 3 (UI on http://localhost:8080)
	docker compose --profile airflow up -d --build airflow

airflow-trigger:  ## Trigger the commerceiq_pipeline DAG
	docker compose exec airflow airflow dags unpause commerceiq_pipeline
	docker compose exec airflow airflow dags trigger commerceiq_pipeline

airflow-down:  ## Stop Airflow
	docker compose --profile airflow stop airflow

dashboard:  ## Streamlit app on the local warehouse (http://localhost:8501)
	$(PY) -m streamlit run dashboard/app.py

dashboard-demo:  ## Streamlit app on the read-only demo dataset (no database)
	COMMERCEIQ_DATA_BACKEND=demo $(PY) -m streamlit run dashboard/app.py

dashboard-docker:  ## Demo dashboard in Docker
	docker compose --profile dashboard up -d --build dashboard

test: lint test-unit test-integration  ## Lint + unit + integration + smoke tests
	$(PY) -m pytest tests/smoke -q

test-unit:  ## Unit tests (synthetic fixtures)
	$(PY) -m pytest tests/unit -q

test-integration:  ## Integration tests against the local warehouse
	$(PY) -m pytest tests/integration -q

test-fixture:  ## Full ingest + dbt build on a synthetic fixture in database commerceiq_test
	-docker compose exec -T warehouse psql -U commerceiq -d commerceiq -c "create database commerceiq_test" >/dev/null 2>&1
	WAREHOUSE_DB=commerceiq_test WAREHOUSE_PORT=5433 WAREHOUSE_USER=commerceiq WAREHOUSE_PASSWORD=commerceiq_local_dev \
	  PY=$(PY) DBT=$(DBT) scripts/ci_fixture_build.sh

lint:  ## Ruff
	$(PY) -m ruff check .

format:  ## Ruff autofix
	$(PY) -m ruff check --fix .

benchmarks:  ## Query/index, load, storage and dashboard benchmarks -> reports/benchmarks.md
	$(PY) -m scripts.benchmarks

incremental-demo:  ## Demonstrate chronological incremental batches -> reports/incremental_demo.md
	$(PY) -m scripts.incremental_demo

clean:  ## Remove generated caches (keeps data and the warehouse)
	rm -rf .pytest_cache .ruff_cache dbt_commerceiq/target dbt_commerceiq/logs
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
