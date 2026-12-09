"""Data access for the dashboard: PostgreSQL warehouse or the precomputed read-only demo dataset."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import pandas as pd

from commerceiq.config import get_settings
from dashboard.services.datasets import AUDIT_QUERIES, ITEM_EXPLORER_SQL, MART_TABLES, ORDER_EXPLORER_SQL

POSTGRES_SALT = "commerceiq-dashboard"


class DataUnavailable(RuntimeError):
    """Raised when a dataset has not been built yet (e.g. pipeline not run)."""


class DataService:
    def __init__(self, backend: str | None = None):
        s = get_settings()
        self.backend = (backend or s.data_backend).lower()
        self.demo_dir: Path = s.demo_dir
        self.analytics_dir: Path = s.analytics_out_dir if self.backend == "postgres" else s.demo_dir / "analytics"
        self.artifacts_dir: Path = s.artifacts_dir if self.backend == "postgres" else s.demo_dir / "artifacts"
        self.reports_dir: Path = s.reports_dir

    # -- tables ----------------------------------------------------------------------------------
    def table(self, name: str) -> pd.DataFrame:
        if self.backend == "demo":
            path = self.demo_dir / f"{name}.parquet"
            if not path.exists():
                raise DataUnavailable(f"Demo dataset {path.name} not found - run `make demo-data`.")
            return pd.read_parquet(path)
        from commerceiq.db import read_sql
        if name in MART_TABLES:
            return read_sql(f"select * from analytics.{name}")
        if name == "order_explorer":
            return read_sql(ORDER_EXPLORER_SQL, params={"salt": POSTGRES_SALT})
        if name == "item_explorer":
            return read_sql(ITEM_EXPLORER_SQL, params={"salt": POSTGRES_SALT})
        if name in AUDIT_QUERIES:
            return read_sql(AUDIT_QUERIES[name])
        raise KeyError(name)

    # -- analysis outputs and model artifacts ----------------------------------------------------
    def analysis(self, name: str) -> pd.DataFrame:
        path = self.analytics_dir / f"{name}.parquet"
        if not path.exists():
            raise DataUnavailable(f"{path.name} not found - run `make analytics`.")
        return pd.read_parquet(path)

    def analysis_json(self, name: str):
        path = self.analytics_dir / f"{name}.json"
        if not path.exists():
            raise DataUnavailable(f"{path.name} not found - run `make analytics`.")
        return json.loads(path.read_text())

    def artifact(self, model: str, name: str) -> pd.DataFrame:
        path = self.artifacts_dir / model / f"{name}.parquet"
        if not path.exists():
            raise DataUnavailable(f"{model}/{path.name} not found - run `make train`.")
        return pd.read_parquet(path)

    def artifact_json(self, model: str, name: str = "metadata"):
        path = self.artifacts_dir / model / f"{name}.json"
        if not path.exists():
            raise DataUnavailable(f"{model}/{path.name} not found - run `make train`.")
        return json.loads(path.read_text())

    def model_path(self, model: str) -> Path:
        return self.artifacts_dir / model / "model.joblib"

    def quality_report(self) -> dict:
        path = (self.demo_dir / "data_quality_report.json") if self.backend == "demo" else self.reports_dir / "data_quality_report.json"
        if not path.exists():
            raise DataUnavailable("data_quality_report.json not found - run `make ingest`.")
        return json.loads(path.read_text())

    def health(self) -> dict:
        """Startup/health check used by the app header and `python -m dashboard.healthcheck`."""
        status = {"backend": self.backend}
        try:
            k = self.table("mart_executive_kpis")
            status.update(ok=True, kpi_rows=int(len(k)))
        except Exception as exc:  # noqa: BLE001 - surfaced to the UI, never swallowed silently
            status.update(ok=False, error=str(exc))
        return status


@lru_cache(maxsize=2)
def get_service(backend: str | None = None) -> DataService:
    return DataService(backend)
