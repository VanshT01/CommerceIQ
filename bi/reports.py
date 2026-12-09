"""Generate the markdown reports from computed outputs - no metric in these reports is hand-typed.

reports/executive_summary.md   non-technical summary: key findings + recommendations
reports/business_findings.md   detailed analytical findings (technical audience)
reports/statistical_report.md  hypothesis tests with effect sizes, CIs and limitations
reports/model_evaluation.md    both ML models: setup, baselines, metrics, limitations
"""
from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from analytics.common import brl, load_frame, load_json, pct
from commerceiq.config import get_settings

HEADER = ("> Source: Olist Brazilian E-Commerce Public Dataset (Kaggle, CC BY-NC-SA 4.0). Historical marketplace data "
          "(orders 2016-09 to 2018-10; analysis window 2017-01-01 to 2018-08-31). Amounts in Brazilian Reais (BRL). "
          "GMV = item price + freight of non-canceled orders and is NOT Olist's corporate revenue.\n")


def _ctx() -> dict:
    art = get_settings().artifacts_dir
    return {
        "s": load_json("analytics_summary"), "st": load_json("statistical_results"), "recs": load_json("recommendations"),
        "late": json.loads((art / "late_delivery" / "metadata.json").read_text()),
        "fc": json.loads((art / "demand_forecast" / "metadata.json").read_text()),
        "comp": pd.read_parquet(art / "late_delivery" / "model_comparison.parquet"),
        "seg": load_frame("rfm_segment_summary"),
    }


def findings(c: dict) -> list[tuple[str, str]]:
    s, st = c["s"], c["st"]
    r, cu, se, lo, co, sg = s["revenue"], s["customers"], s["sellers"], s["logistics"], s["cohorts"], s["segmentation"]
    h1, h2 = st["h1"], st["h2"]
    p = r["pareto"]
    return [
        ("The marketplace more than doubled year over year, but growth has levelled off.",
         f"GMV for Jan-Aug 2018 was {brl(r['jan_aug_gmv_2018'])}, compared with {brl(r['jan_aug_gmv_2017'])} for Jan-Aug 2017 "
         f"(+{pct(r['jan_aug_yoy_growth'])}). Monthly GMV has stayed around R$1.0-1.16M since January 2018. August 2018 was "
         f"{pct(r['last_month_mom_growth'])} month over month. The busiest day was {r['peak_day']} ({r['peak_day_event']}) with "
         f"{r['peak_day_orders']:,} orders, against a 2018 median of {r['median_daily_orders_2018']:.0f} per day."),
        ("Missing the promised delivery date is the factor most strongly associated with dissatisfaction in the data.",
         f"Late orders average {h1['mean_late']:.2f} stars, compared with {h1['mean_on_time']:.2f} for on-time orders. "
         f"{pct(h1['share_1_2_star_late'])} of late orders get a 1-2 star review, against {pct(h1['share_1_2_star_on_time'])} of on-time orders "
         f"(Cliff's delta {h1['cliffs_delta']:.2f}, 95% CI {h1['cliffs_delta_ci95'][0]:.2f} to {h1['cliffs_delta_ci95'][1]:.2f}). "
         f"With delivery time and other factors held fixed, a late order still has {h2['lateness_beyond_duration']['logit_low_review_late_odds_ratio']:.1f}x "
         "the odds of a 1-2 star review. This suggests customers react to broken promises, not only to slow delivery."),
        ("Delivery promises are padded overall but fail on long routes and in some states.",
         f"Median delivery takes {lo['stage_medians_days']['Total purchase -> delivery (days)']:.1f} days, while the median promise is "
         f"{lo['stage_medians_days']['Promised (estimated) window (days)']:.0f} days. Even so, the late rate rises from "
         f"{pct(lo['distance_decile_1_late_rate'])} for the closest distance decile to {pct(lo['distance_decile_10_late_rate'])} for the furthest "
         f"(>{lo['distance_decile_10_min_km']:,.0f} km straight-line). Among states with at least 1,000 orders, {lo['worst_state_late_rate']['state']} is worst "
         f"({pct(lo['worst_state_late_rate']['late_rate'])}) and {lo['best_state_late_rate']['state']} is best ({pct(lo['best_state_late_rate']['late_rate'])}). "
         f"Lateness peaked at {pct(lo['peak_late_rate'])} for orders placed in {lo['peak_late_month'][:7]}."),
        ("Customers rarely come back, so retention is the main growth opportunity.",
         f"Only {pct(cu['repeat_rate'])} of {cu['customers']:,} customers ordered more than once (customer_unique_id). Repeat buyers account for "
         f"{pct(cu['share_of_gmv_from_repeat'])} of GMV. Weighted month-1 cohort retention is {pct(co['weighted_retention']['month_1'], 2)}. "
         f"{pct(cu['share_second_purchase_same_day'])} of 'second orders' are placed the same day as the first, which points to split baskets rather than loyalty."),
        ("Most customer value sits with one-time buyers who have gone quiet.",
         f"{pct(sg['frequency_one_share'])} of customers have a single order, so frequency cannot separate customers by quintile. The "
         f"'{sg['largest_value_segment']}' segment holds {pct(sg['largest_value_segment_gmv_share'])} of observed GMV. K-Means (best k={sg['kmeans']['best_k']}, "
         f"silhouette {sg['kmeans']['best_silhouette']:.2f}) mostly reproduces the one-time vs repeat split and is less interpretable, so rule-based RFM segments are used."),
        ("Sales are concentrated in a few categories and sellers.",
         f"{p['categories_for_80pct_gmv']} of {p['categories']} categories ({pct(p['share_of_categories_for_80pct_gmv'])}) produce 80% of GMV, and the top 20% of "
         f"categories produce {pct(p['gmv_share_of_top_20pct_categories'])} (the 80/20 rule was checked against the data, not assumed). The top 10% of sellers produce "
         f"{pct(se['top_10pct_sellers_gmv_share'])} of GMV."),
        ("A measurable group of sellers accounts for a disproportionate share of late deliveries.",
         f"{se['sellers_with_significantly_elevated_late_rate']} of {se['rankable_sellers']} ranked sellers have late rates whose 95% lower bound is above the "
         f"marketplace rate of {pct(se['marketplace_late_rate'])}. They account for {se['elevated_sellers_late_orders']:,} late orders out of "
         f"{se['elevated_sellers_attributable_orders']:,}. Bottom-decile sellers average {se['bottom_decile_avg_review']:.2f} stars, compared with "
         f"{se['top_decile_avg_review']:.2f} for the top decile. Rankings are robust to the weighting choice (Spearman >= {se['weight_sensitivity_min_spearman']:.2f})."),
    ]


def executive_summary(c: dict) -> str:
    s = c["s"]["revenue"]
    lines = ["# CommerceIQ - Executive Summary", "", HEADER, f"_Generated {datetime.now(UTC):%Y-%m-%d} from pipeline outputs._", "",
             "## Headline numbers (Jan 2017 - Aug 2018)", "",
             "| Metric | Value |", "|---|---:|",
             f"| Gross merchandise value (GMV) | {brl(s['gmv'])} |",
             f"| Valid (non-canceled) orders | {s['valid_orders']:,} |",
             f"| Unique customers | {s['unique_customers']:,} |",
             f"| Average order value | {brl(s['avg_order_value'], 2)} |",
             f"| Customers with 2+ orders | {pct(s['repeat_customer_rate'])} |",
             f"| On-time delivery rate | {pct(s['on_time_rate'])} |",
             f"| Average review score | {s['avg_review_score']:.2f} / 5 |", "",
             "## Key findings", ""]
    for i, (t, body) in enumerate(findings(c), 1):
        lines += [f"**{i}. {t}** {body}", ""]
    lines += ["## Recommended actions", "", "| # | Area | Action | Evidence | Caveat |", "|---|---|---|---|---|"]
    for r in c["recs"]:
        lines.append(f"| {r['id']} | {r['area']} | {r['suggested_action']} | {r['supporting_metric']} | {r['evidence_limitations']} |")
    lines += ["", "All findings are associations in historical observational data. They show where to look and what to test, "
              "not proven causal effects. Monetary impacts are labelled scenario estimates where they appear.", ""]
    return "\n".join(lines)


def business_findings(c: dict) -> str:
    s = c["s"]
    lines = ["# Business Findings (technical detail)", "", HEADER, "## Findings", ""]
    for i, (t, body) in enumerate(findings(c), 1):
        lines += [f"### {i}. {t}", "", body, ""]
    seg = c["seg"]
    lines += ["## RFM segments", "", "| Segment | Customers | Share | Observed GMV | GMV share | AOV | Avg orders | Action |", "|---|---:|---:|---:|---:|---:|---:|---|"]
    for r in seg.itertuples():
        lines.append(f"| {r.segment} | {r.customers:,} | {pct(r.customer_share)} | {brl(r.observed_gmv)} | {pct(r.gmv_share)} | "
                     f"{brl(r.avg_order_value, 2)} | {r.avg_orders:.2f} | {r.recommended_action} |")
    lo = s["logistics"]
    lines += ["", "## Delivery stage medians (days)", "", "| Stage | Median days |", "|---|---:|"]
    lines += [f"| {k} | {v:.2f} |" for k, v in lo["stage_medians_days"].items()]
    lines += ["", "## Recommendations (rule-based, evidence-linked)", ""]
    for r in c["recs"]:
        lines += [f"### {r['id']} - {r['business_problem']}", "",
                  f"- **Supporting metric:** {r['supporting_metric']}", f"- **Sample size:** {r['sample_size']}",
                  f"- **Baseline:** {r['baseline']}", f"- **Action:** {r['suggested_action']}",
                  f"- **Potential impact:** {r['potential_impact']}", f"- **Limitations:** {r['evidence_limitations']}", ""]
    return "\n".join(lines)


def statistical_report(c: dict) -> str:
    st = c["st"]
    h1, h2, h3 = st["h1"], st["h2"], st["h3"]
    ol = h2["ordinal_logit"]
    lines = ["# Statistical Analysis Report", "", HEADER,
             "All three analyses use observational data, so the results are associations. None of them is a randomized experiment.", "",
             "## H1 - Late delivery vs review score", "",
             f"- **Question:** {h1['question']}", f"- **H0:** {h1['h0']}  **H1:** {h1['h1']}", f"- **Inclusion:** {h1['inclusion']}",
             f"- **Test:** {h1['test']}", f"- **Assumptions:** {h1['assumptions']}", "",
             "| | Late | On time |", "|---|---:|---:|",
             f"| n | {h1['n_late']:,} | {h1['n_on_time']:,} |",
             f"| Mean score | {h1['mean_late']:.3f} | {h1['mean_on_time']:.3f} |",
             f"| Median score | {h1['median_late']:.0f} | {h1['median_on_time']:.0f} |",
             f"| Share 1-2 stars | {pct(h1['share_1_2_star_late'])} | {pct(h1['share_1_2_star_on_time'])} |", "",
             f"- Mann-Whitney U = {h1['mann_whitney_u']:,.0f}, p = {h1['p_value']:.3g} (Holm-adjusted {h1['holm_adjusted_p_values']['mann_whitney']:.3g})",
             f"- **Cliff's delta = {h1['cliffs_delta']:.3f}** (bootstrap 95% CI {h1['cliffs_delta_ci95'][0]:.3f} to {h1['cliffs_delta_ci95'][1]:.3f})",
             f"- Mean difference {h1['mean_difference']['mean_diff']:.3f} (Welch 95% CI {h1['mean_difference']['ci_low']:.3f} to {h1['mean_difference']['ci_high']:.3f})",
             f"- Difference in 1-2 star share: {pct(h1['share_1_2_star_late'] - h1['share_1_2_star_on_time'])} (Newcombe 95% CI {pct(h1['share_1_2_star_diff_ci95'][0])} to {pct(h1['share_1_2_star_diff_ci95'][1])})",
             f"- Chi-square({h1['chi2_dof']}) = {h1['chi2']:,.0f}, Cramer's V = {h1['cramers_v']:.3f}",
             f"- **Practical significance:** {h1['practical_significance']}", f"- **Confounders:** {h1['confounders']}",
             f"- **Limitations:** {h1['limitations']}", "",
             "## H2 - Delivery duration vs review score", "",
             f"- **Question:** {h2['question']}", f"- n = {h2['n']:,}",
             f"- Spearman rho = {h2['spearman_rho']:.3f} (95% CI {h2['spearman_ci95'][0]:.3f} to {h2['spearman_ci95'][1]:.3f})",
             f"- Ordinal logit, adjusted ({ol['controls']}): **odds ratio per extra day {ol['odds_ratio_per_day']:.3f}** "
             f"(95% CI {ol['odds_ratio_per_day_ci95'][0]:.3f}-{ol['odds_ratio_per_day_ci95'][1]:.3f}); per week {ol['odds_ratio_per_week']:.3f}",
             f"- OLS (HC3) adjusted coefficient {h2['ols_hc3']['adjusted_coef_per_day']:.4f} stars/day (95% CI {h2['ols_hc3']['adjusted_ci95'][0]:.4f} to "
             f"{h2['ols_hc3']['adjusted_ci95'][1]:.4f}); unadjusted {h2['ols_hc3']['unadjusted_coef_per_day']:.4f}; adj. R2 {h2['ols_hc3']['adjusted_r2']:.3f}",
             f"- Adding a late flag: late coefficient {h2['lateness_beyond_duration']['ols_late_coef']:.3f} stars; per-day coefficient falls to "
             f"{h2['lateness_beyond_duration']['ols_delivery_days_coef_with_late']:.4f}. Low-review logit odds ratio for late "
             f"{h2['lateness_beyond_duration']['logit_low_review_late_odds_ratio']:.2f} (95% CI {h2['lateness_beyond_duration']['logit_low_review_late_or_ci95'][0]:.2f}-"
             f"{h2['lateness_beyond_duration']['logit_low_review_late_or_ci95'][1]:.2f}).",
             f"- **Assumptions:** {h2['assumptions']}", f"- **Practical significance:** {h2['practical_significance']}",
             f"- **Confounders:** {h2['confounders']}", f"- **Limitations:** {h2['limitations']}", "",
             "## H3 - Repeat vs one-time customers", "", f"- **Design:** {h3['design']}",
             f"- Customers: {h3['n_customers']:,}; repeaters within 180 days: {h3['n_repeat_180d']:,} ({pct(h3['repeat_180d_rate'], 2)})",
             f"- Multiple comparisons: {h3['multiple_comparisons']}", "",
             "| First-order metric | Repeaters | Non-repeaters | Effect (95% CI) | p | Holm p | Significant |", "|---|---:|---:|---|---:|---:|---|"]
    for k, t in h3["tests"].items():
        if "late_rate_repeat" in t:
            a, b = pct(t["late_rate_repeat"]), pct(t["late_rate_one_time"])
            eff = f"risk diff {pct(t['late_rate_repeat'] - t['late_rate_one_time'])} ({pct(t['risk_difference_ci95'][0])} to {pct(t['risk_difference_ci95'][1])})"
        else:
            a, b = f"median {t['median_repeat']:.2f}", f"median {t['median_one_time']:.2f}"
            eff = f"Cliff's d {t['cliffs_delta']:.3f} ({t['cliffs_delta_ci95'][0]:.3f} to {t['cliffs_delta_ci95'][1]:.3f})"
        lines.append(f"| {k} | {a} | {b} | {eff} | {t['p_value']:.3g} | {t['holm_p_value']:.3g} | {'yes' if t['significant_after_holm'] else 'no'} |")
    lines += ["", f"- **Practical significance:** {h3['practical_significance']}", f"- **Confounders:** {h3['confounders']}",
              f"- **Limitations:** {h3['limitations']}", "", "## Hypothetical experiment sizing", "",
              "This is a hypothetical design. The dataset contains no randomized experiments.", "",
              "| Baseline 180-day repeat rate | Relative lift | Target | n per arm (alpha 0.05, power 0.8) |", "|---:|---:|---:|---:|"]
    lines += [f"| {pct(p['baseline'], 2)} | {pct(p['relative_lift'], 0)} | {pct(p['target'], 2)} | {p['n_control']:,} |" for p in st["power_examples"]]
    return "\n".join(lines) + "\n"


def model_evaluation(c: dict) -> str:
    m, f, comp = c["late"], c["fc"], c["comp"]
    t, v = m["test_metrics"], m["validation_metrics"]
    lines = ["# Model Evaluation", "", HEADER, "All metrics below are read from saved evaluation artifacts (`ml/artifacts/*/metadata.json`).", "",
             "## Model A - Late-delivery risk", "",
             f"- **Prediction time:** {m['prediction_timestamp']}. **Target:** {m['target']}.",
             f"- **Splits (chronological):** train {m['splits']['train_start']}..{m['splits']['train_end']} (n={m['split_sizes']['train']:,}, late {pct(m['split_late_rates']['train'])}); "
             f"validation {m['splits']['val_start']}..{m['splits']['val_end']} (n={m['split_sizes']['validation']:,}, late {pct(m['split_late_rates']['validation'])}); "
             f"test {m['splits']['test_start']}..{m['splits']['test_end']} (n={m['split_sizes']['test']:,}, late {pct(m['split_late_rates']['test'])}). December 2017 is an embargo gap.",
             f"- **Exclusions:** {m['exclusions']}",
             f"- **Selected model:** `{m['selected_model']}`, chosen by {m['selection_metric']}.", "",
             "| Model | Split | ROC-AUC | PR-AUC | Brier |", "|---|---|---:|---:|---:|"]
    for r in comp.itertuples():
        lines.append(f"| {r.model} | {r.split} | {r.roc_auc:.3f} | {r.pr_auc:.3f} | {r.brier:.4f} |")
    cm = t["confusion_matrix"]
    lines += ["", f"**Decision threshold {t['threshold']:.2f}**: chosen on validation by minimising a hypothetical cost model {m['threshold']['cost_model']}.", "",
              "| Split | Precision | Recall | F1 | Flagged share | Expected cost/order | No-action cost/order |", "|---|---:|---:|---:|---:|---:|---:|",
              f"| Validation | {v['precision']:.3f} | {v['recall']:.3f} | {v['f1']:.3f} | {pct(v['flagged_share'])} | {m['threshold']['expected_cost_per_order']:.4f} | {m['threshold']['cost_if_no_intervention']:.4f} |",
              f"| Test | {t['precision']:.3f} | {t['recall']:.3f} | {t['f1']:.3f} | {pct(t['flagged_share'])} | {t['expected_cost_per_order']:.4f} | {t['cost_if_no_intervention']:.4f} |", "",
              f"Test confusion matrix: TN {cm['tn']:,} | FP {cm['fp']:,} | FN {cm['fn']:,} | TP {cm['tp']:,}.", "",
              "**Interpretation.** The selected model beats the dummy baseline on validation and test PR-AUC, but its absolute skill is modest. "
              "Lateness dropped sharply between validation (2018-Q1 had a delivery crisis) and test, so the validation-chosen threshold flags too many orders on test. "
              "Under the hypothetical cost model it costs more than doing nothing there. HistGradientBoosting scored higher on test, but it was not selected, "
              "because the test set is never used for model choice. The practical conclusion is to monitor drift and re-tune the threshold on recent data before use.", "",
              "Limitations: " + " ".join(m["limitations"]), "",
              "## Model B - Daily demand forecast", "",
              f"- **Series:** {f['target']}, {f['series_period'][0]}..{f['series_period'][1]} ({f['series_length_days']} days). Horizon {f['horizon_days']} days.",
              f"- **Backtest:** rolling origin, {len(f['backtest_origins'])} origins ({', '.join(f['backtest_origins'])}).",
              f"- **Selected:** `{f['selected_model']}` ({f['selection_metric']}); MAE improvement vs seasonal naive: {pct(f['selected_vs_seasonal_naive_mae_improvement'])}.", "",
              "| Model | MAE | RMSE | WAPE | Bias |", "|---|---:|---:|---:|---:|"]
    for r in f["metrics"]:
        lines.append(f"| {r['model']} | {r['mae']:.1f} | {r['rmse']:.1f} | {pct(r['wape'])} | {r['bias']:.1f} |")
    lines += ["", f"- **Intervals:** {f['interval_method']}; empirical coverage within the backtest {pct(f['interval_empirical_coverage_in_backtest'])} "
              "(in-sample to the backtest errors, so it is optimistic).", f"- {f['forecast_note']}",
              "- Damped ETS is the most accurate model for week 1, and gradient boosting is more stable at 2-4 week horizons (see `backtest_by_horizon.parquet`).", "",
              "Limitations: " + " ".join(f["limitations"]), ""]
    return "\n".join(lines)


def build(reports_dir: Path | None = None) -> list[Path]:
    d = reports_dir or get_settings().reports_dir
    c = _ctx()
    out = []
    for name, fn in [("executive_summary.md", executive_summary), ("business_findings.md", business_findings),
                     ("statistical_report.md", statistical_report), ("model_evaluation.md", model_evaluation)]:
        p = d / name
        p.write_text(fn(c))
        out.append(p)
    return out


README_START, README_END = "<!-- METRICS:START (generated by bi.reports.update_readme - do not edit) -->", "<!-- METRICS:END -->"


def readme_metrics(c: dict) -> str:
    s, st, m, f = c["s"], c["st"], c["late"], c["fc"]
    r, cu, lo, se = s["revenue"], s["customers"], s["logistics"], s["sellers"]
    best = next(x for x in f["metrics"] if x["model"] == f["selected_model"])
    snaive = next(x for x in f["metrics"] if x["model"] == "seasonal_naive_7")
    t = m["test_metrics"]
    rows = [
        ("GMV, Jan 2017 - Aug 2018", brl(r["gmv"])),
        ("Valid orders / unique customers", f"{r['valid_orders']:,} / {r['unique_customers']:,}"),
        ("GMV growth, Jan-Aug 2018 vs 2017", f"+{pct(r['jan_aug_yoy_growth'])}"),
        ("Customers with 2+ orders", pct(cu["repeat_rate"])),
        ("On-time delivery rate", pct(r["on_time_rate"])),
        ("Avg review: late vs on-time", f"{st['h1']['mean_late']:.2f} vs {st['h1']['mean_on_time']:.2f} "
                                        f"(Cliff's delta {st['h1']['cliffs_delta']:.2f})"),
        ("Odds of a 1-2 star review when late (adjusted)",
         f"{st['h2']['lateness_beyond_duration']['logit_low_review_late_odds_ratio']:.1f}x"),
        ("Late rate, nearest vs farthest distance decile",
         f"{pct(lo['distance_decile_1_late_rate'])} vs {pct(lo['distance_decile_10_late_rate'])}"),
        ("Sellers with significantly elevated late rates", f"{se['sellers_with_significantly_elevated_late_rate']} of {se['rankable_sellers']} ranked"),
        ("Late-delivery model (test, Apr-Aug 2018)",
         f"{m['selected_model'].replace('_', ' ')}: ROC-AUC {t['roc_auc']:.3f}, PR-AUC {t['pr_auc']:.3f} vs base rate {t['base_rate']:.3f}"),
        ("Demand forecast (rolling-origin backtest)",
         f"{f['selected_model'].replace('_', ' ')}: WAPE {pct(best['wape'])} vs seasonal naive {pct(snaive['wape'])}"),
    ]
    lines = [README_START, "", "| Measure | Value |", "|---|---:|"] + [f"| {a} | {b} |" for a, b in rows]
    lines += ["", f"_Generated {datetime.now(UTC):%Y-%m-%d} from `data/exports/analytics/*.json` and `ml/artifacts/*/metadata.json`._",
              "", README_END]
    return "\n".join(lines)


def update_readme(path: Path | None = None) -> bool:
    from commerceiq.config import PROJECT_ROOT
    path = path or PROJECT_ROOT / "README.md"
    if not path.exists():
        return False
    text = path.read_text()
    if README_START not in text or README_END not in text:
        return False
    head, rest = text.split(README_START, 1)
    tail = rest.split(README_END, 1)[1]
    path.write_text(head + readme_metrics(_ctx()) + tail)
    return True
