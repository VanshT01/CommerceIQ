"""CommerceIQ end-to-end pipeline DAG (Airflow 3).

acquire -> validate -> profile -> export parquet -> load raw -> dbt run -> dbt test
        -> refresh analytics -> train/score models -> publish reports & extracts

* Steps come from pipeline_steps.py (shared with the non-Airflow local runner).
* Each task runs in the isolated project virtualenv (COMMERCEIQ_PYTHON) via BashOperator, keeping
  Airflow's pinned dependencies separate from the pipeline's (SQLAlchemy 2, dbt 1.10, sklearn).
* Default trigger rule all_success: a failed validation or dbt test stops every downstream task,
  so no invalid analytics or extracts are published.
* The Olist data is a static historical snapshot: the DAG is manual/batch (schedule=None) and every
  task is idempotent, so reruns and backfills are safe. It is NOT a live feed.
"""
from __future__ import annotations

import os
import subprocess
from datetime import datetime, timedelta

try:  # Airflow 3
    from airflow.providers.standard.operators.bash import BashOperator
    from airflow.sdk import DAG
except ImportError:  # pragma: no cover - Airflow 2 fallback
    from airflow import DAG
    from airflow.operators.bash import BashOperator

from pipeline_steps import STEPS

PROJECT_HOME = os.getenv("COMMERCEIQ_HOME", "/opt/commerceiq")
PYTHON = os.getenv("COMMERCEIQ_PYTHON", "/opt/commerceiq-venv/bin/python")
DBT = os.path.join(os.path.dirname(PYTHON), "dbt")


def _status(action: str, run_id: str, *extra: str) -> None:
    subprocess.run([PYTHON, "-m", "scripts.pipeline_status", action, run_id, *extra], cwd=PROJECT_HOME, check=False)


def on_failure(context) -> None:
    ti = context["task_instance"]
    _status("failed", context["run_id"], f"task {ti.task_id} failed")


def on_success(context) -> None:
    _status("success", context["run_id"])


default_args = {
    "owner": "commerceiq",
    "retries": 2,
    "retry_delay": timedelta(minutes=2),
    "retry_exponential_backoff": True,
    "on_failure_callback": on_failure,
}

with DAG(
    dag_id="commerceiq_pipeline",
    description="Olist ingestion -> dbt warehouse -> analytics -> ML -> BI extracts",
    start_date=datetime(2024, 1, 1),
    schedule=None,
    catchup=False,
    max_active_runs=1,
    default_args=default_args,
    tags=["commerceiq", "batch", "historical"],
    doc_md=__doc__,
) as dag:
    env = {
        "CQ_PY": PYTHON, "CQ_DBT": DBT, "COMMERCEIQ_RUN_ID": "{{ run_id }}",
        "PYTHONPATH": PROJECT_HOME, "PATH": os.environ.get("PATH", ""),
    }
    start = BashOperator(
        task_id="start_run", bash_command=f'cd {PROJECT_HOME} && "{PYTHON}" -m scripts.pipeline_status start "{{{{ run_id }}}}" airflow',
        env=env, append_env=True, execution_timeout=timedelta(minutes=5))
    previous = start
    for step in STEPS:
        task = BashOperator(
            task_id=step.task_id,
            bash_command=f"cd {PROJECT_HOME} && {step.command}",
            env=env, append_env=True,
            execution_timeout=timedelta(minutes=step.timeout_minutes),
            doc_md=step.description,
        )
        previous >> task
        previous = task
    finish = BashOperator(
        task_id="mark_run_success", bash_command="echo 'pipeline complete'", env=env, append_env=True,
        on_success_callback=on_success, execution_timeout=timedelta(minutes=5))
    previous >> finish
