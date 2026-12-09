"""Tableau-ready CSV extracts (aggregated, documented grain) + data dictionary."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from analytics.common import load_frame
from bi.glossary import GLOSSARY
from commerceiq.config import PROJECT_ROOT
from commerceiq.db import read_sql

EXTRACTS = {
    "executive_kpis": ("select * from analytics.mart_executive_kpis", "One row per reporting scope.", "mart_executive_kpis"),
    "monthly_revenue": ("select * from analytics.mart_monthly_revenue order by month", "One row per calendar month.", "mart_monthly_revenue"),
    "customer_cohorts": ("select * from analytics.mart_customer_cohorts order by cohort_month, period_number",
                         "One row per (cohort_month, period_number); observable periods only.", "mart_customer_cohorts"),
    "rfm_segments": ("""select segment, r_score, f_score, m_score, count(*) as customers, sum(monetary) as observed_gmv,
                               avg(monetary) as avg_spend, avg(recency_days) as avg_recency_days, avg(frequency) as avg_orders
                        from analytics.mart_customer_rfm group by 1, 2, 3, 4 order by 1, 2, 3, 4""",
                     "One row per (segment, R, F, M score cell); aggregated - no customer identifiers.", "mart_customer_rfm"),
    "seller_performance": ("select * from analytics.mart_seller_performance order by gmv desc", "One row per seller.",
                           "mart_seller_performance"),
    "logistics_performance": ("select * from analytics.mart_delivery_performance order by purchase_month, customer_state",
                              "One row per (purchase_month, customer_state), delivered orders.", "mart_delivery_performance"),
    "geographic_performance": ("select * from analytics.mart_geographic_performance order by gmv desc", "One row per state.",
                               "mart_geographic_performance"),
}


def _dbt_descriptions() -> dict[str, dict[str, str]]:
    path = PROJECT_ROOT / "dbt_commerceiq" / "target" / "manifest.json"
    if not path.exists():
        return {}
    man = json.loads(path.read_text())
    return {n["name"]: {c: v.get("description", "") for c, v in n.get("columns", {}).items()}
            for n in man["nodes"].values() if n["resource_type"] == "model"}


def build(out_dir: Path) -> pd.DataFrame:
    out_dir.mkdir(parents=True, exist_ok=True)
    desc = _dbt_descriptions()
    dictionary = []
    for name, (sql, grain, model) in EXTRACTS.items():
        df = read_sql(sql)
        df.to_csv(out_dir / f"{name}.csv", index=False)
        for c in df.columns:
            dictionary.append({"extract": f"{name}.csv", "grain": grain, "column": c, "dtype": str(df[c].dtype),
                               "description": desc.get(model, {}).get(c) or GLOSSARY.get(c, ""), "source_model": model})
    seg = load_frame("rfm_segment_summary")
    seg.to_csv(out_dir / "rfm_segment_summary.csv", index=False)
    d = pd.DataFrame(dictionary)
    d.to_csv(out_dir / "data_dictionary.csv", index=False)
    return d
