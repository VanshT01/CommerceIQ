"""Build the read-only public-demo dataset (data/demo) from the warehouse and analysis outputs.

Contains only aggregates, state-level geography and pseudonymous integer keys (random salt per build,
discarded afterwards). Raw source files, customer_unique_id, order_id, zip codes and coordinates
below state level are never written. Validated with `validate_demo_dataset`.
"""
from __future__ import annotations

import json
import secrets
import shutil
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from commerceiq.config import get_settings
from commerceiq.db import read_sql
from commerceiq.logging import get_logger
from dashboard.services.datasets import AUDIT_QUERIES, ITEM_EXPLORER_SQL, MART_TABLES, ORDER_EXPLORER_SQL

log = get_logger("bi.demo")
FORBIDDEN_COLUMNS = {"customer_unique_id", "customer_id", "order_id", "review_id", "customer_zip_code_prefix",
                     "zip_code_prefix", "latitude", "longitude", "customer_city"}
ARTIFACT_FILES = {
    "late_delivery": ["model.joblib", "metadata.json", "model_comparison.parquet", "feature_importance.parquet",
                      "segment_performance.parquet", "curve_pr.parquet", "curve_roc.parquet", "curve_calibration.parquet",
                      "threshold_costs.parquet"],
    "demand_forecast": ["metadata.json", "backtest_overall.parquet", "backtest_by_horizon.parquet", "forecast.parquet",
                        "history.parquet", "residuals.parquet", "weekday_profile.parquet", "backtest_predictions.parquet"],
}


def build(out: Path | None = None) -> dict:
    s = get_settings()
    out = out or s.demo_dir
    if out.exists():
        shutil.rmtree(out)
    (out / "analytics").mkdir(parents=True)
    salt = secrets.token_hex(16)  # never persisted
    written = {}
    for name in MART_TABLES:
        written[name] = _write(read_sql(f"select * from analytics.{name}"), out / f"{name}.parquet")
    written["order_explorer"] = _write(read_sql(ORDER_EXPLORER_SQL, params={"salt": salt}), out / "order_explorer.parquet")
    written["item_explorer"] = _write(read_sql(ITEM_EXPLORER_SQL, params={"salt": salt}), out / "item_explorer.parquet")
    for name, sql in AUDIT_QUERIES.items():
        written[name] = _write(read_sql(sql), out / f"{name}.parquet")
    for f in s.analytics_out_dir.iterdir():
        if f.suffix in (".parquet", ".json"):
            shutil.copy2(f, out / "analytics" / f.name)
    for model, files in ARTIFACT_FILES.items():
        (out / "artifacts" / model).mkdir(parents=True, exist_ok=True)
        for fn in files:
            shutil.copy2(s.artifacts_dir / model / fn, out / "artifacts" / model / fn)
    shutil.copy2(s.reports_dir / "data_quality_report.json", out / "data_quality_report.json")
    manifest = {"built_at": datetime.now(UTC).isoformat(), "tables": written,
                "privacy": "aggregates + pseudonymous integer keys; state-level geography only"}
    (out / "_manifest.json").write_text(json.dumps(manifest, indent=2))
    validate_demo_dataset(out)
    log.info("demo dataset built", extra={"dir": str(out), "tables": len(written)})
    return manifest


def _write(df: pd.DataFrame, path: Path) -> int:
    df.to_parquet(path, index=False)
    return int(len(df))


def validate_demo_dataset(out: Path) -> None:
    """Fail the build if any identifying column leaks into the demo dataset."""
    for p in out.rglob("*.parquet"):
        cols = set(pd.read_parquet(p).columns) if p.stat().st_size else set()
        leaked = cols & FORBIDDEN_COLUMNS
        if leaked and p.parent.name != "artifacts":
            raise ValueError(f"{p} contains identifying columns {leaked}")
    oe, ie = out / "order_explorer.parquet", out / "item_explorer.parquet"
    if oe.exists() and ie.exists():
        o, i = pd.read_parquet(oe), pd.read_parquet(ie)
        joined = i.merge(o[["order_key", "purchase_date", "order_status"]], on="order_key", how="left", suffixes=("", "_o"))
        if joined["purchase_date_o"].isna().any() or (joined["order_status"] != joined["order_status_o"]).any():
            raise ValueError("item_explorer.order_key does not map consistently onto order_explorer.order_key")
