"""Seller scorecard analysis: distributions, weight sensitivity and statistically elevated late rates.

Attribution: service outcomes are measured on single-seller orders only (see dbt model
int_sellers__order_outcomes). Only sellers with >= min_seller_orders attributable delivered orders
are ranked, to avoid small-sample rankings.
"""
from __future__ import annotations

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

from analytics.common import PALETTE, mart, save_frame, save_json, savefig, style

BASE_WEIGHTS = {"on_time": 0.35, "review": 0.35, "handoff": 0.15, "cancel": 0.15}
ALTERNATIVE_WEIGHTS = {
    "equal": {"on_time": 0.25, "review": 0.25, "handoff": 0.25, "cancel": 0.25},
    "delivery_heavy": {"on_time": 0.50, "review": 0.20, "handoff": 0.15, "cancel": 0.15},
    "review_heavy": {"on_time": 0.20, "review": 0.50, "handoff": 0.15, "cancel": 0.15},
    "no_handoff": {"on_time": 0.40, "review": 0.40, "handoff": 0.0, "cancel": 0.20},
}


def wilson_interval(successes: np.ndarray, n: np.ndarray, z: float = 1.96) -> tuple[np.ndarray, np.ndarray]:
    n = np.asarray(n, dtype=float)
    p = np.asarray(successes, dtype=float) / n
    denom = 1 + z**2 / n
    centre = (p + z**2 / (2 * n)) / denom
    half = z * np.sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / denom
    return centre - half, centre + half


def composite(df: pd.DataFrame, w: dict) -> pd.Series:
    pr = pd.DataFrame({
        "on_time": df["on_time_rate"].rank(pct=True, method="average"),
        "review": df["avg_review_score"].rank(pct=True, method="average"),
        "handoff": (-df["late_handoff_rate"]).rank(pct=True, method="average").fillna(0.5),
        "cancel": (-df["cancel_rate"]).rank(pct=True, method="average"),
    })
    return 100 * sum(pr[k] * v for k, v in w.items())


def sensitivity(rankable: pd.DataFrame) -> dict:
    base = composite(rankable, BASE_WEIGHTS)
    base_bottom = set(rankable.loc[base <= base.quantile(0.10), "seller_id"])
    out = {}
    for name, w in ALTERNATIVE_WEIGHTS.items():
        alt = composite(rankable, w)
        bottom = set(rankable.loc[alt <= alt.quantile(0.10), "seller_id"])
        out[name] = {"weights": w, "spearman_vs_base": float(stats.spearmanr(base, alt).statistic),
                     "bottom_decile_jaccard_vs_base": len(base_bottom & bottom) / len(base_bottom | bottom)}
    return out


def elevated_late_sellers(rankable: pd.DataFrame, marketplace_late_rate: float) -> pd.DataFrame:
    late = np.round(rankable["late_rate"] * rankable["attributable_delivered_orders"]).astype(int)
    lo, hi = wilson_interval(late, rankable["attributable_delivered_orders"])
    df = rankable.assign(late_orders=late, late_rate_ci_low=lo, late_rate_ci_high=hi)
    flagged = df[df["late_rate_ci_low"] > marketplace_late_rate].sort_values("late_orders", ascending=False)
    return flagged[["seller_id", "seller_state", "attributable_delivered_orders", "late_orders", "late_rate",
                    "late_rate_ci_low", "late_rate_ci_high", "avg_review_score", "gmv", "composite_score"]]


def charts(s: pd.DataFrame, rankable: pd.DataFrame) -> list[str]:
    style()
    paths = []
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.5))
    axes[0].hist(rankable["on_time_rate"] * 100, bins=30, color=PALETTE[0])
    axes[0].set_title("On-time rate of ranked sellers (%)")
    axes[1].hist(rankable["avg_review_score"], bins=30, color=PALETTE[1])
    axes[1].set_title("Average review score of ranked sellers")
    paths.append(str(savefig(fig, "seller_distributions")))
    sg = s.sort_values("gmv", ascending=False)
    cum = sg["gmv"].cumsum() / sg["gmv"].sum()
    fig, ax = plt.subplots()
    ax.plot(np.arange(1, len(sg) + 1) / len(sg) * 100, cum * 100)
    ax.set_xlabel("% of sellers (ranked by GMV)")
    ax.set_title("Seller GMV concentration (cumulative %)")
    paths.append(str(savefig(fig, "seller_concentration")))
    return paths


def run() -> dict:
    s = mart("mart_seller_performance")
    rankable = s[s["is_rankable"]].copy()
    kpi = mart("mart_executive_kpis", where="where period_scope = 'analysis_window'").iloc[0]
    market_late = 1 - float(kpi["on_time_rate"])
    flagged = elevated_late_sellers(rankable, market_late)
    save_frame(flagged, "sellers_elevated_late_rate")
    sens = sensitivity(rankable)
    save_json(sens, "seller_weight_sensitivity")
    sg = s.sort_values("gmv", ascending=False)
    top10pct = sg.head(max(1, round(0.1 * len(sg))))["gmv"].sum() / sg["gmv"].sum()
    return {
        "active_sellers": int(len(s)), "rankable_sellers": int(len(rankable)),
        "rankable_share_of_gmv": float(rankable["gmv"].sum() / s["gmv"].sum()),
        "top_10pct_sellers_gmv_share": float(top10pct),
        "marketplace_late_rate": market_late,
        "sellers_with_significantly_elevated_late_rate": int(len(flagged)),
        "elevated_sellers_attributable_orders": int(flagged["attributable_delivered_orders"].sum()),
        "elevated_sellers_late_orders": int(flagged["late_orders"].sum()),
        "elevated_sellers_avg_review": float(np.average(flagged["avg_review_score"], weights=flagged["attributable_delivered_orders"])) if len(flagged) else None,
        "bottom_decile_avg_review": float(rankable[rankable["performance_tier"] == "Bottom 10%"]["avg_review_score"].mean()),
        "top_decile_avg_review": float(rankable[rankable["performance_tier"] == "Top 10%"]["avg_review_score"].mean()),
        "weight_sensitivity_min_spearman": min(v["spearman_vs_base"] for v in sens.values()),
        "figures": charts(s, rankable),
    }
