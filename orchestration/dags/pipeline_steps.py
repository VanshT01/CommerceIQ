"""Single source of truth for CommerceIQ pipeline steps.

Used by BOTH the Airflow DAG (commerceiq_pipeline.py) and the lightweight local runner
(scripts/run_pipeline.py), so the orchestrated and non-orchestrated pipelines cannot drift apart.
Each step is a shell command executed from the project root with the project's Python interpreter
($CQ_PY) and dbt ($CQ_DBT). Steps are idempotent: re-running any step produces the same state.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Step:
    task_id: str
    command: str
    timeout_minutes: int
    description: str


DBT = '"$CQ_DBT" {cmd} --project-dir dbt_commerceiq --profiles-dir dbt_commerceiq'


def _dbt_with_audit(cmd: str, label: str) -> str:
    # Record dbt node results in audit.dbt_results even when dbt fails, then propagate dbt's exit code.
    return (f"{DBT.format(cmd=cmd)}; rc=$?; "
            f'"$CQ_PY" -m scripts.record_dbt_results {label} || true; exit $rc')


STEPS: list[Step] = [
    Step("acquire_source_data", '"$CQ_PY" -m ingestion.pipeline download', 20,
         "Locate or download the Olist dataset and write checksums."),
    Step("validate_source_files", '"$CQ_PY" -m ingestion.pipeline validate', 15,
         "Schema, type, key and FK validation. Fails the run on blocking issues."),
    Step("generate_profiling_report", '"$CQ_PY" -m ingestion.pipeline profile', 15,
         "Write reports/data_quality_report.md/json."),
    Step("export_parquet", '"$CQ_PY" -m ingestion.pipeline export-parquet', 15,
         "Validated, typed data -> data/processed/*.parquet (+ quarantine)."),
    Step("load_postgres_raw", '"$CQ_PY" -m ingestion.pipeline load', 30,
         "Idempotent transactional load into the raw schema with audit records."),
    Step("dbt_transform", DBT.format(cmd="seed") + " && { " + _dbt_with_audit("run", "run") + "; }", 30,
         "Build staging, intermediate, dimension, fact and mart models."),
    Step("dbt_test", _dbt_with_audit("test", "test"), 20,
         "dbt schema, relationship, reconciliation and business-invariant tests. Failure blocks publishing."),
    Step("refresh_analytics", '"$CQ_PY" -m analytics.run_all', 30,
         "Revenue, customer, cohort, seller, logistics and statistical analyses."),
    Step("train_and_score_models", '"$CQ_PY" -m ml.train', 45,
         "Late-delivery classifier and demand forecaster with evaluation artifacts."),
    Step("publish_reports_and_extracts", '"$CQ_PY" -m bi.build_exports', 20,
         "Recommendations, Tableau/Excel extracts and the read-only demo dataset."),
]
