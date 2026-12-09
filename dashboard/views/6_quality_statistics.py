import pandas as pd
import plotly.express as px
import streamlit as st

from dashboard.components import theme, ui
from dashboard.components.fmt import num, pct
from dashboard.services import cache

ui.header("Data Quality & Statistics", "Source validation, pipeline audit trail, dbt test results and hypothesis tests")

tab_q, tab_p, tab_s, tab_m = st.tabs(["🧪 Source data quality", "⚙️ Pipeline & tests", "📐 Statistical tests", "📖 Metric definitions"])

with tab_q:
    q, err = cache.safe(cache.quality_report)
    if err:
        ui.empty_state("Data quality report", "Run `make ingest`.")
    else:
        rows = [{"source": k, "file": v["filename"], "rows": v["rows"], "valid": v["valid_rows"], "rejected": v["rejected_rows"],
                 "duplicate keys": f"{v['duplicate_key_rows']:,}" if v["duplicate_key_rows"] is not None else "n/a (no natural key)", "flagged anomalies": sum(v.get("flags", {}).values()),
                 "sha256": v["checksum_sha256"][:12] + "…"} for k, v in q["sources"].items()]
        src = pd.DataFrame(rows)
        ui.kpi_row([
            {"label": "Source files", "value": str(len(src))},
            {"label": "Rows validated", "value": num(src["rows"].sum())},
            {"label": "Rows rejected", "value": num(src["rejected"].sum()), "delta": "quarantined with reason"},
            {"label": "Rows flagged", "value": num(src["flagged anomalies"].sum()), "delta": "kept, documented"},
            {"label": "Blocking failures", "value": str(len(q["blocking_failures"])),
             "direction": "up" if not q["blocking_failures"] else "down"},
        ])
        st.dataframe(src, hide_index=True, use_container_width=True)
        ui.section("Flagged anomalies (kept in the data, handled downstream)")
        fl = pd.DataFrame([{"source": k, "check": c, "rows": n} for k, v in q["sources"].items() for c, n in v.get("flags", {}).items() if n])
        if len(fl):
            st.dataframe(fl.sort_values("rows", ascending=False), hide_index=True, use_container_width=True)
        ui.section("Referential integrity")
        fk = pd.DataFrame([{"relationship": k, "orphans": v["orphans"], "severity": v["severity"],
                            "sample": ", ".join(map(str, v.get("orphan_values_sample", [])[:3]))} for k, v in q["foreign_keys"].items()])
        st.dataframe(fk, hide_index=True, use_container_width=True)
        ui.section("Column profile")
        pick = st.selectbox("Source", list(q["sources"]))
        prof = pd.DataFrame(q["sources"][pick]["column_profile"]).T.reset_index(names="column")
        keep = [c for c in ["column", "logical_type", "missing", "missing_pct", "distinct", "min", "max", "missing_expected_reason"] if c in prof]
        st.dataframe(prof[keep], hide_index=True, use_container_width=True)

with tab_p:
    runs, e1 = cache.safe(cache.table, "audit_pipeline_runs")
    ing, e2 = cache.safe(cache.table, "audit_ingestion")
    dbt, e3 = cache.safe(cache.table, "audit_dbt_results")
    cnt, e4 = cache.safe(cache.table, "warehouse_row_counts")
    if runs is not None:
        ui.section("Pipeline runs")
        st.dataframe(runs.head(20), hide_index=True, use_container_width=True)
    if ing is not None:
        ui.section("File ingestion audit (latest per source)")
        latest = ing.sort_values("started_at").groupby("source_name").tail(1)
        st.dataframe(latest, hide_index=True, use_container_width=True)
    if dbt is not None and len(dbt):
        ui.section("Latest dbt invocation results")
        last = dbt[dbt["generated_at"] == dbt["generated_at"].max()]
        c1, c2 = st.columns([1, 2])
        summ = last.groupby(["resource_type", "status"], as_index=False).size()
        c1.dataframe(summ, hide_index=True, use_container_width=True)
        fig = px.bar(summ, x="resource_type", y="size", color="status", title="dbt nodes by status",
                     color_discrete_map={"pass": theme.TEAL, "success": theme.TEAL, "warn": theme.AMBER, "error": theme.RED, "fail": theme.RED})
        c2.plotly_chart(fig, use_container_width=True)
        nonpass = last[~last["status"].isin(["pass", "success"])]
        if len(nonpass):
            st.markdown("**Non-passing nodes**")
            st.dataframe(nonpass[["unique_id", "status", "failures", "message"]], hide_index=True, use_container_width=True)
    if cnt is not None:
        ui.section("Warehouse row counts")
        st.dataframe(cnt, hide_index=True, use_container_width=True)
    if all(x is None for x in (runs, ing, dbt, cnt)):
        ui.empty_state("Pipeline audit tables", "Run the pipeline (`make pipeline`).")

with tab_s:
    stt, err = cache.safe(cache.analysis_json, "statistical_results")
    if err:
        ui.empty_state("Statistical results", "Run `make analytics`.")
    else:
        h1, h2, h3 = stt["h1"], stt["h2"], stt["h3"]
        ui.warn("All tests use observational data, so the results are associations and not causal effects. "
                "Effect sizes and confidence intervals matter more than p-values: with tens of thousands of orders, even tiny differences are 'significant'.")
        st.markdown(f"#### H1 · {h1['question']}")
        ui.kpi_row([
            {"label": "Mean review: late vs on-time", "value": f"{h1['mean_late']:.2f} vs {h1['mean_on_time']:.2f}",
             "delta": f"n = {num(h1['n_late'])} / {num(h1['n_on_time'])}"},
            {"label": "Cliff's delta (95% CI)", "value": f"{h1['cliffs_delta']:.2f}",
             "delta": f"{h1['cliffs_delta_ci95'][0]:.2f} to {h1['cliffs_delta_ci95'][1]:.2f} · large effect"},
            {"label": "1–2 star share", "value": f"{pct(h1['share_1_2_star_late'])} vs {pct(h1['share_1_2_star_on_time'])}"},
            {"label": "Cramér's V", "value": f"{h1['cramers_v']:.2f}", "delta": f"Mann-Whitney p = {h1['p_value']:.1e}"},
        ])
        st.caption(f"Test: {h1['test']}. Confounders: {h1['confounders']}")
        st.markdown(f"#### H2 · {h2['question']}")
        ol, lb = h2["ordinal_logit"], h2["lateness_beyond_duration"]
        ui.kpi_row([
            {"label": "Spearman ρ (95% CI)", "value": f"{h2['spearman_rho']:.3f}", "delta": f"{h2['spearman_ci95'][0]:.3f} to {h2['spearman_ci95'][1]:.3f}"},
            {"label": "Ordinal-logit OR per week", "value": f"{ol['odds_ratio_per_week']:.2f}", "delta": "odds of a higher star rating, adjusted"},
            {"label": "OR of 1–2★ if late (adjusted)", "value": f"{lb['logit_low_review_late_odds_ratio']:.1f}×",
             "delta": f"95% CI {lb['logit_low_review_late_or_ci95'][0]:.1f}–{lb['logit_low_review_late_or_ci95'][1]:.1f}"},
        ])
        st.caption(f"Controls: {ol['controls']}. {h2['practical_significance']}")
        st.markdown("#### H3 · Repeat vs one-time customers")
        st.caption(h3["design"])
        t3 = pd.DataFrame([{"first-order metric": k, "effect": (f"Cliff's δ {t['cliffs_delta']:.3f}" if "cliffs_delta" in t
                                                                 else f"risk diff {pct(t['late_rate_repeat'] - t['late_rate_one_time'])}"),
                            "p": t["p_value"], "Holm p": t["holm_p_value"], "significant after Holm": t["significant_after_holm"]}
                           for k, t in h3["tests"].items()])
        st.dataframe(t3, hide_index=True, use_container_width=True, column_config={
            "p": st.column_config.NumberColumn(format="%.4f"), "Holm p": st.column_config.NumberColumn(format="%.4f")})
        st.caption(h3["practical_significance"])
        st.markdown("#### Hypothetical retention experiment: sample size")
        st.caption("This is not an experiment in the data. It shows the sample size a randomized test of a retention campaign would need, "
                   "starting from the observed 180-day repeat rate.")
        from analytics.power import sample_size_two_proportions
        c1, c2, c3 = st.columns(3)
        base = c1.number_input("Baseline repeat rate", 0.001, 0.5, float(round(h3["repeat_180d_rate"], 4)), format="%.4f")
        lift = c2.slider("Relative lift to detect", 0.05, 1.0, 0.25, 0.05)
        power = c3.slider("Power", 0.5, 0.95, 0.8, 0.05)
        n = sample_size_two_proportions(base, lift, power=power)
        st.metric("Customers needed per arm (α = 0.05, two-sided)", num(n["n_control"]), delta=f"total {num(n['n_control'] + n['n_treatment'])}", delta_color="off")

with tab_m:
    st.markdown("""
| Metric | Definition |
|---|---|
| **GMV** | Sum of item price + freight for orders not canceled/unavailable. Marketplace merchandise value, **not** Olist revenue. |
| **Valid order** | Order whose status is not `canceled` or `unavailable`. |
| **AOV** | GMV / valid orders. |
| **Customer** | `customer_unique_id` (a person). `customer_id` is per-order in Olist and is never used to count customers. |
| **Repeat rate** | Share of customers with ≥2 valid orders in the window. Also reported for customers observed ≥180 days. |
| **On-time / late** | Delivered calendar date ≤ / > estimated delivery date; only delivered orders with both dates. |
| **Delivery days** | Purchase timestamp → customer delivery timestamp. |
| **Order review** | Latest-answered review linked to the order (review_id is not unique in the source). |
| **Cohort retention** | Share of a first-purchase-month cohort buying in month *k*; unobservable cells are blank, not zero. |
| **Seller attribution** | Delivery/review metrics from single-seller orders only; rank requires ≥30 such delivered orders. |
| **Reliable month** | Fully observed month with ≥10% of the median monthly order count; growth rates only between reliable months. |
""")
    st.caption("Full definitions are in docs/metric_definitions.md and the dbt docs.")
