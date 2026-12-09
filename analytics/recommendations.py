"""Transparent, rule-based business recommendations generated from computed analytics.

No generative model is used. Each rule reads actual outputs (marts, analytics files, model metadata),
fires only when its evidence threshold is met, and records the supporting metric, sample size,
comparison baseline, suggested action, potential impact and evidence limitations. Any monetary
figure is a SCENARIO estimate with its assumptions spelled out - never a promised saving.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass

import pandas as pd

from analytics.common import brl, load_frame, load_json, mart, pct, save_json
from commerceiq.config import get_settings


@dataclass
class Recommendation:
    id: str
    area: str
    priority: int  # 1 = highest
    business_problem: str
    supporting_metric: str
    sample_size: str
    baseline: str
    suggested_action: str
    potential_impact: str
    evidence_limitations: str


def rule_late_delivery_reviews(stats: dict) -> Recommendation | None:
    h1 = stats["h1"]
    if h1["holm_adjusted_p_values"]["mann_whitney"] >= 0.05 or abs(h1["cliffs_delta"]) < 0.33:
        return None
    return Recommendation(
        "R1", "Logistics / CX", 1,
        "Late deliveries are strongly associated with poor reviews.",
        f"Mean review {h1['mean_late']:.2f} for late vs {h1['mean_on_time']:.2f} for on-time orders; "
        f"{pct(h1['share_1_2_star_late'])} of late orders get 1-2 stars vs {pct(h1['share_1_2_star_on_time'])}. "
        f"Cliff's delta {h1['cliffs_delta']:.2f} (95% CI {h1['cliffs_delta_ci95'][0]:.2f} to {h1['cliffs_delta_ci95'][1]:.2f}).",
        f"{h1['n_late']:,} late and {h1['n_on_time']:,} on-time reviewed orders (2017-01..2018-08).",
        "On-time delivered orders.",
        "Treat promise-date reliability as a satisfaction KPI: set realistic estimated dates on routes that are "
        "often late, and send a proactive delay message when an order is at risk.",
        "Fewer 1-2 star reviews. Size the benefit with a controlled test of proactive messaging.",
        "Observational association; H2 shows it persists after observable controls but causality is not proven.")


def rule_sellers(sellers_summary: dict, flagged: pd.DataFrame) -> Recommendation | None:
    if flagged.empty:
        return None
    return Recommendation(
        "R2", "Marketplace / Sellers", 1,
        "A small set of high-volume sellers has late-delivery rates that are well above the marketplace rate.",
        f"{len(flagged)} ranked sellers have a 95% Wilson lower bound on their late rate above the marketplace rate "
        f"of {pct(sellers_summary['marketplace_late_rate'])}; together they account for {int(flagged['late_orders'].sum()):,} late "
        f"orders out of {int(flagged['attributable_delivered_orders'].sum()):,} attributable deliveries.",
        f"Sellers with >= 30 attributable (single-seller) delivered orders; {sellers_summary['rankable_sellers']:,} ranked.",
        "Marketplace late-delivery rate over the same window.",
        "Review these sellers' dispatch SLAs, use their history to adjust promised delivery windows, and run a "
        "seller-improvement programme with monthly scorecard reviews.",
        "Lower late rate where volume is concentrated. Impact depends on how much of the lateness the seller "
        "controls versus the carrier.",
        "Lateness may come from carriers or routes rather than seller behaviour. Multi-seller orders are excluded from attribution.")


def rule_category_satisfaction(cats: pd.DataFrame, overall_review: float) -> Recommendation | None:
    c = cats[(cats["orders"] >= 1000)].copy()
    c = c[c["avg_review_score"] < overall_review - 0.1].sort_values("gmv", ascending=False)
    if c.empty:
        return None
    top = c.head(4)
    names = ", ".join(f"{r.category_label} ({r.avg_review_score:.2f}, late {pct(r.late_rate)})" for r in top.itertuples())
    return Recommendation(
        "R3", "Category management", 2,
        "Several high-volume categories have below-average customer satisfaction.",
        f"Categories with >= 1,000 orders and an average review below {overall_review - 0.1:.2f}: {names}.",
        f"{int(top['orders'].sum()):,} orders across the listed categories.",
        f"Marketplace average review {overall_review:.2f}.",
        "Investigate drivers per category (delivery, product quality, listing accuracy) using review text and "
        "returns data. Prioritise by GMV.",
        f"The listed categories represent {pct(top['gmv_share'].sum())} of GMV, so better satisfaction there affects many customers.",
        "Category review averages mix product and delivery effects. Review text is not analysed here.")


def rule_regions(geo: pd.DataFrame, overall_late: float) -> Recommendation | None:
    g = geo[geo["orders"] >= 500].sort_values("late_rate", ascending=False)
    worst = g[g["late_rate"] > 1.5 * overall_late].head(4)
    if worst.empty:
        return None
    names = ", ".join(f"{r.state_code} ({pct(r.late_rate)}, {r.avg_delivery_days:.1f} days)" for r in worst.itertuples())
    return Recommendation(
        "R4", "Logistics", 2,
        "Some states have delivery lateness well above the marketplace average.",
        f"States with late rate > 1.5x the marketplace rate: {names}.",
        f"{int(worst['orders'].sum()):,} valid orders in those states.",
        f"Marketplace late rate {pct(overall_late)}.",
        "Recalibrate estimated delivery dates for these destinations and evaluate regional carrier or "
        "fulfilment partners. Most sellers are in SP, so distance is a structural driver.",
        "More reliable delivery promises for customers in under-served regions.",
        "Straight-line distance is only a proxy for route difficulty. State aggregates hide variation within each state.")


def rule_retention(cust: dict, rfm_summary: pd.DataFrame) -> Recommendation | None:
    hv = rfm_summary.set_index("segment")
    if "High-Value Lapsed" not in hv.index:
        return None
    row = hv.loc["High-Value Lapsed"]
    return Recommendation(
        "R5", "CRM / Marketing", 2,
        "Repeat purchasing is rare, and many high-spending one-time customers have gone quiet.",
        f"Only {pct(cust['repeat_rate'])} of customers placed more than one order. The 'High-Value Lapsed' segment holds "
        f"{int(row['customers']):,} customers ({pct(row['customer_share'])}) and {pct(row['gmv_share'])} of observed GMV. "
        f"Median time to a second purchase is {cust['median_days_to_second_purchase']:.0f} days.",
        f"{cust['customers']:,} customers with valid orders in the analysis window.",
        "All customers.",
        "Pilot a targeted reactivation campaign for High-Value Lapsed customers, with a randomized holdout "
        "group to measure lift (see the power calculator for sample sizes).",
        "Scenario only: if a campaign moved the 180-day repeat rate of this segment by +1 percentage point at "
        f"the segment's average order value ({brl(float(row['avg_order_value']))}), incremental GMV would be about "
        f"{brl(0.01 * float(row['customers']) * float(row['avg_order_value']))}. This is an assumption, not an observed effect.",
        "No campaign or marketing data is available, so the lift is unknown. Repeat purchases on other channels are not observed.")


def rule_forecast(meta: dict, forecast: pd.DataFrame) -> Recommendation | None:
    if forecast.empty:
        return None
    peak = forecast.loc[forecast["forecast"].idxmax()]
    m = {r["model"]: r for r in meta["metrics"]}
    sel = m[meta["selected_model"]]
    return Recommendation(
        "R6", "Operations planning", 3,
        "Daily demand has strong weekday patterns and event spikes that capacity plans should anticipate.",
        f"Selected model {meta['selected_model']} backtest WAPE {pct(sel['wape'])} vs seasonal-naive "
        f"{pct(m['seasonal_naive_7']['wape'])}. Forecast peak {peak['forecast']:.0f} orders on {pd.Timestamp(peak['date']).date()} "
        f"(80% interval {peak['lower_80']:.0f}-{peak['upper_80']:.0f}).",
        f"{meta['series_length_days']} days of history, {len(meta['backtest_origins'])} rolling backtest origins.",
        "Seasonal-naive (same weekday last week) forecast.",
        "Use the forecast and its interval for weekly staffing and carrier capacity planning, and plan "
        "separate surge capacity for Black-Friday-type events.",
        "Fewer capacity shortfalls during demand peaks. Value depends on current planning accuracy, which is not observed.",
        "Forecast accuracy is about ±24% per day (WAPE). Only one Black Friday is in the history. The Sep-2018 forecast cannot be validated.")


def rule_late_model(meta: dict) -> Recommendation | None:
    t = meta["test_metrics"]
    return Recommendation(
        "R7", "Data science", 3,
        "Late-delivery risk can be ranked only modestly at approval time, and the right threshold depends on the current late rate.",
        f"Test PR-AUC {t['pr_auc']:.3f} vs base rate {t['base_rate']:.3f}; ROC-AUC {t['roc_auc']:.3f}. Under the hypothetical "
        f"cost model the validation-chosen threshold costs {t['expected_cost_per_order']:.3f} vs {t['cost_if_no_intervention']:.3f} "
        "with no intervention on the test period, because lateness fell from "
        f"{pct(meta['split_late_rates']['validation'])} (validation) to {pct(meta['split_late_rates']['test'])} (test).",
        f"{meta['split_sizes']['test']:,} test orders.",
        "Dummy (prior) classifier.",
        "Use the score only for low-cost actions (proactive messaging), monitor drift monthly, and add carrier "
        "and tracking events before using it for costly interventions.",
        "Gives a way to focus attention on risky orders. Not yet strong enough to automate costly decisions.",
        "Strong temporal drift. Carrier data is missing. The costs are hypothetical.")


def generate() -> list[Recommendation]:
    stats = load_json("statistical_results")
    summary = load_json("analytics_summary")
    flagged = load_frame("sellers_elevated_late_rate")
    rfm = load_frame("rfm_segment_summary")
    kpi = mart("mart_executive_kpis", where="where period_scope = 'analysis_window'").iloc[0]
    art = get_settings().artifacts_dir
    recs = [
        rule_late_delivery_reviews(stats),
        rule_sellers(summary["sellers"], flagged),
        rule_category_satisfaction(mart("mart_category_performance"), float(kpi["avg_review_score"])),
        rule_regions(mart("mart_geographic_performance"), 1 - float(kpi["on_time_rate"])),
        rule_retention(summary["customers"], rfm),
    ]
    fmeta = art / "demand_forecast" / "metadata.json"
    if fmeta.exists():
        recs.append(rule_forecast(json.loads(fmeta.read_text()), pd.read_parquet(art / "demand_forecast" / "forecast.parquet")))
    lmeta = art / "late_delivery" / "metadata.json"
    if lmeta.exists():
        recs.append(rule_late_model(json.loads(lmeta.read_text())))
    return sorted([r for r in recs if r is not None], key=lambda r: (r.priority, r.id))


def run() -> list[dict]:
    recs = [asdict(r) for r in generate()]
    save_json(recs, "recommendations")
    return recs
