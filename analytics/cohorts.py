"""Acquisition-cohort retention with explicit right-censoring.

mart_customer_cohorts only contains observable (cohort, period) cells; pivoting therefore yields NaN
(not 0) for future periods that could not be observed before the end of the analysis window.
"""
from __future__ import annotations

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from analytics.common import mart, save_frame, savefig, style


def cohorts() -> pd.DataFrame:
    return mart("mart_customer_cohorts", where="order by cohort_month, period_number")


def retention_matrix(c: pd.DataFrame, value: str = "retention_rate") -> pd.DataFrame:
    m = c.pivot(index="cohort_month", columns="period_number", values=value)
    m.index = pd.to_datetime(m.index).strftime("%Y-%m")
    return m


def summary(c: pd.DataFrame) -> dict:
    m = retention_matrix(c)
    sizes = c[c["period_number"] == 0].set_index("cohort_month")["cohort_size"]
    weighted = {}
    for p in (1, 3, 6, 12):
        cells = c[c["period_number"] == p]
        if len(cells):
            weighted[f"month_{p}"] = float((cells["active_customers"].sum()) / cells["cohort_size"].sum())
    cum = c[c["period_number"] == 6]
    return {
        "cohorts": int(m.shape[0]),
        "censored_cells": int(m.isna().sum().sum()),
        "observable_cells": int(m.notna().sum().sum()),
        "weighted_retention": weighted,
        "cumulative_repeat_rate_by_month_6_weighted": float(
            (cum["cumulative_repeat_rate"] * cum["cohort_size"]).sum() / cum["cohort_size"].sum()) if len(cum) else None,
        "largest_cohort": str(sizes.idxmax()), "largest_cohort_size": int(sizes.max()),
        "cohorts_with_6m_observed": int(len(cum)),
    }


def heatmap(c: pd.DataFrame) -> str:
    style()
    m = retention_matrix(c).drop(columns=[0]) * 100
    fig, ax = plt.subplots(figsize=(12, 7))
    masked = np.ma.masked_invalid(m.values)
    im = ax.imshow(masked, aspect="auto", cmap="Blues", vmin=0, vmax=np.nanpercentile(m.values, 98))
    ax.set_xticks(range(m.shape[1]), m.columns)
    ax.set_yticks(range(m.shape[0]), m.index)
    ax.set_xlabel("Months since first purchase (blank = not yet observable)")
    ax.set_title("Monthly retention by acquisition cohort (%)")
    fig.colorbar(im, ax=ax)
    return str(savefig(fig, "cohort_retention_heatmap"))


def run() -> dict:
    c = cohorts()
    save_frame(retention_matrix(c).reset_index(), "cohort_retention_matrix")
    contribution = c.groupby("cohort_month", as_index=False).agg(cohort_size=("cohort_size", "max"),
                                                                 total_gmv=("period_gmv", "sum"))
    contribution["gmv_share"] = contribution["total_gmv"] / contribution["total_gmv"].sum()
    save_frame(contribution, "cohort_revenue_contribution")
    out = summary(c)
    out["figures"] = [heatmap(c)]
    return out
