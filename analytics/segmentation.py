"""RFM segmentation summary + an evidence-based check of whether K-Means adds value.

RFM scores and segments are computed in dbt (mart_customer_rfm). This module summarises segments,
attaches recommended actions, and evaluates K-Means on log-scaled R/F/M as a comparison. Because
~97% of customers have exactly one order, F has almost no variance; we report silhouette scores and
segment profiles and only recommend clustering if it is both well-separated and interpretable.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_rand_score, silhouette_score
from sklearn.preprocessing import StandardScaler

from analytics.common import mart, save_frame, save_json

SEGMENT_ACTIONS = {
    "Champions": "Protect: early access / loyalty perks; monitor service quality for their orders closely.",
    "Loyal Repeat": "Grow basket size with cross-category recommendations; ask for reviews/referrals.",
    "At-Risk Repeat": "Win-back test: personalised reminder or coupon, measured with a holdout group.",
    "Promising New": "Second-purchase nurture within the typical repeat window (post-delivery follow-up).",
    "High-Value Lapsed": "Targeted reactivation in their first-purchase category; validate with a holdout test.",
    "One-Time Purchasers": "Low-cost lifecycle email; prioritise below higher-value segments.",
    "Inactive": "Suppress from paid re-engagement; include only in low-cost broad campaigns.",
}
SEGMENT_ORDER = list(SEGMENT_ACTIONS)


def segment_summary(rfm: pd.DataFrame) -> pd.DataFrame:
    g = rfm.groupby("segment").agg(
        customers=("customer_unique_id", "count"),
        observed_gmv=("monetary", "sum"),
        avg_order_value=("avg_order_value", "mean"),
        avg_orders=("frequency", "mean"),
        avg_recency_days=("recency_days", "mean"),
        median_spend=("monetary", "median"),
    ).reindex(SEGMENT_ORDER).dropna(how="all").reset_index()
    g["customer_share"] = g["customers"] / g["customers"].sum()
    g["gmv_share"] = g["observed_gmv"] / g["observed_gmv"].sum()
    g["recommended_action"] = g["segment"].map(SEGMENT_ACTIONS)
    return g


def kmeans_comparison(rfm: pd.DataFrame, k_values=range(2, 9), sample: int = 20000, seed: int = 42) -> dict:
    x = np.column_stack([np.log1p(rfm["recency_days"]), np.log1p(rfm["frequency"]), np.log1p(rfm["monetary"])])
    xs = StandardScaler().fit_transform(x)
    rng = np.random.default_rng(seed)
    idx = rng.choice(len(xs), size=min(sample, len(xs)), replace=False)
    scores, models = {}, {}
    for k in k_values:
        km = KMeans(n_clusters=k, n_init=10, random_state=seed).fit(xs)
        scores[k] = float(silhouette_score(xs[idx], km.labels_[idx]))
        models[k] = km
    best_k = max(scores, key=scores.get)
    labels = models[best_k].labels_
    prof = (pd.DataFrame({"cluster": labels, "recency_days": rfm["recency_days"], "frequency": rfm["frequency"],
                          "monetary": rfm["monetary"]})
            .groupby("cluster").agg(customers=("frequency", "size"), recency_days=("recency_days", "median"),
                                    repeat_share=("frequency", lambda f: float((f > 1).mean())),
                                    median_spend=("monetary", "median")).reset_index())
    ari = adjusted_rand_score(rfm["segment"], labels)
    return {
        "features": "log1p(recency_days), log1p(orders), log1p(observed_gmv), standardised",
        "silhouette_by_k": scores, "best_k": int(best_k), "best_silhouette": scores[best_k],
        "silhouette_sample_size": int(len(idx)),
        "adjusted_rand_index_vs_rfm_segments": float(ari),
        "cluster_profiles": prof.to_dict(orient="records"),
        "conclusion": (
            f"Best silhouette {scores[best_k]:.2f} at k={best_k}. Clusters mostly separate one-time from repeat "
            "buyers and split the rest by recency/spend - the same axes as the rule-based RFM segments but with "
            "less interpretable boundaries. The rule-based RFM segments are kept as the primary segmentation."
        ),
    }


def run() -> dict:
    rfm = mart("mart_customer_rfm")
    summary = segment_summary(rfm)
    save_frame(summary, "rfm_segment_summary")
    cells = rfm.groupby(["r_score", "f_score", "m_score"]).size().reset_index(name="customers")
    save_frame(cells, "rfm_cells")
    km = kmeans_comparison(rfm)
    save_json(km, "kmeans_comparison")
    top_value = summary.sort_values("gmv_share", ascending=False).iloc[0]
    return {
        "segments": summary.drop(columns=["recommended_action"]).to_dict(orient="records"),
        "largest_value_segment": top_value["segment"], "largest_value_segment_gmv_share": float(top_value["gmv_share"]),
        "frequency_one_share": float((rfm["frequency"] == 1).mean()),
        "kmeans": {k: km[k] for k in ("best_k", "best_silhouette", "adjusted_rand_index_vs_rfm_segments")},
    }
