"""Customer analytics on customer_unique_id (the person), never customer_id (order-scoped).

All spend is OBSERVED historical GMV within the analysis window - not predicted lifetime value.
"""
from __future__ import annotations

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from analytics.common import PALETTE, mart, save_frame, savefig, style


def overview() -> pd.DataFrame:
    return mart("mart_customer_overview")


def frequency_distribution(ov: pd.DataFrame) -> pd.DataFrame:
    f = ov["observed_orders"].clip(upper=5).value_counts().sort_index()
    out = f.rename_axis("orders").reset_index(name="customers")
    out["orders"] = out["orders"].map(lambda x: "5+" if x == 5 else str(int(x)))
    out["share"] = out["customers"] / out["customers"].sum()
    return out


def repeat_metrics(ov: pd.DataFrame) -> dict:
    repeat = ov[ov["is_repeat_customer"]]
    # Time-at-risk control: only customers observed for >= 180 days had a fair chance to repeat.
    mature = ov[ov["observation_days"] >= 180]
    gaps = repeat["days_to_second_purchase"].dropna()
    return {
        "customers": int(len(ov)),
        "repeat_customers": int(len(repeat)),
        "repeat_rate": float(ov["is_repeat_customer"].mean()),
        "repeat_rate_customers_observed_180d": float(mature["is_repeat_customer"].mean()),
        "customers_observed_180d": int(len(mature)),
        "share_of_gmv_from_repeat": float(repeat["observed_gmv"].sum() / ov["observed_gmv"].sum()),
        "avg_orders_per_customer": float(ov["observed_orders"].mean()),
        "median_days_to_second_purchase": float(gaps.median()),
        "p25_days_to_second_purchase": float(gaps.quantile(0.25)),
        "p75_days_to_second_purchase": float(gaps.quantile(0.75)),
        "share_second_purchase_same_day": float((gaps < 1).mean()),
        "avg_observed_gmv": float(ov["observed_gmv"].mean()),
        "median_recency_days": float(ov["recency_days"].median()),
    }


def acquisition_trend() -> pd.DataFrame:
    m = mart("mart_monthly_revenue", where="order by month")
    return m[["month", "new_customers", "returning_customers", "active_customers", "is_reliable"]]


def charts(ov: pd.DataFrame) -> list[str]:
    style()
    paths = []
    fd = frequency_distribution(ov)
    fig, ax = plt.subplots()
    ax.bar(fd["orders"], fd["customers"], color=PALETTE[0])
    ax.set_yscale("log")
    ax.set_title("Observed orders per customer (log scale) - most customers buy once")
    paths.append(str(savefig(fig, "purchase_frequency")))
    gaps = ov["days_to_second_purchase"].dropna()
    fig, ax = plt.subplots()
    ax.hist(gaps, bins=np.arange(0, 600, 15), color=PALETTE[1])
    ax.set_title("Days between first and second purchase (repeat customers)")
    paths.append(str(savefig(fig, "time_to_second_purchase")))
    acq = acquisition_trend()
    acq = acq[acq["is_reliable"]]
    fig, ax = plt.subplots()
    ax.bar(pd.to_datetime(acq["month"]), acq["new_customers"], width=20, label="New customers")
    ax.bar(pd.to_datetime(acq["month"]), acq["returning_customers"], width=20, bottom=acq["new_customers"], label="Returning customers")
    ax.legend()
    ax.set_title("Monthly active customers: new vs returning")
    paths.append(str(savefig(fig, "customer_acquisition")))
    return paths


def run() -> dict:
    ov = overview()
    save_frame(frequency_distribution(ov), "customer_frequency_distribution")
    save_frame(acquisition_trend(), "customer_acquisition_trend")
    gaps = ov["days_to_second_purchase"].dropna()
    edges = np.concatenate([[0, 1], np.arange(15, 615, 15)])
    counts, _ = np.histogram(gaps.clip(upper=edges[-1] - 1e-9), bins=edges)
    save_frame(pd.DataFrame({"days_from": edges[:-1], "days_to": edges[1:], "customers": counts}), "time_to_second_purchase_hist")
    out = repeat_metrics(ov)
    out["figures"] = charts(ov)
    return out
