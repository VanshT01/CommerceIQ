import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from dashboard.components import theme, ui
from dashboard.components.fmt import num, pct
from dashboard.services import cache

ui.header("Customer Intelligence", "Acquisition, repeat behaviour, RFM segments and cohort retention · person = customer_unique_id")
ui.warn("Global sidebar filters do <b>not</b> apply on this page. Retention and RFM need each customer's complete observed history "
        "inside a fixed window (Jan 2017 – Aug 2018, reference date 2018-09-01); filtering would silently bias them. "
        "All spend is <b>observed historical GMV</b>, not predicted lifetime value.")

summary, err = cache.safe(cache.analysis_json, "analytics_summary")
if err:
    ui.empty_state("Customer analytics", "Run `make analytics`.")
    st.stop()
cu, co, sg = summary["customers"], summary["cohorts"], summary["segmentation"]
ui.kpi_row([
    {"label": "Customers (persons)", "value": num(cu["customers"])},
    {"label": "Repeat customers", "value": pct(cu["repeat_rate"]), "delta": f"{num(cu['repeat_customers'])} with 2+ orders"},
    {"label": "Repeat rate · ≥180d observed", "value": pct(cu["repeat_rate_customers_observed_180d"]),
     "delta": "controls for time at risk", "help_text": "Only customers whose first purchase was at least 180 days before the reference date."},
    {"label": "GMV from repeat buyers", "value": pct(cu["share_of_gmv_from_repeat"])},
    {"label": "Median days to 2nd order", "value": num(cu["median_days_to_second_purchase"]),
     "delta": f"{pct(cu['share_second_purchase_same_day'])} same day"},
])

ui.section("Acquisition and purchase frequency")
c1, c2 = st.columns([3, 2])
with c1:
    acq = cache.analysis("customer_acquisition_trend")
    acq = acq[acq["is_reliable"]].copy()
    acq["month"] = pd.to_datetime(acq["month"])
    fig = go.Figure([go.Bar(x=acq["month"], y=acq["new_customers"], name="New customers", marker_color=theme.NAVY),
                     go.Bar(x=acq["month"], y=acq["returning_customers"], name="Returning customers", marker_color=theme.AMBER)])
    fig.update_layout(barmode="stack", title="Monthly active customers: new vs returning")
    st.plotly_chart(fig, use_container_width=True)
with c2:
    fd = cache.analysis("customer_frequency_distribution")
    fig = px.bar(fd, x="orders", y="customers", log_y=True, text=fd["share"].map(pct), title="Observed orders per customer (log scale)")
    fig.update_layout(xaxis_title="orders per customer", yaxis_title=None)
    st.plotly_chart(fig, use_container_width=True)
h = cache.analysis("time_to_second_purchase_hist")
h["label"] = np.where(h["days_to"] <= 1, "same day", h["days_from"].astype(int).astype(str) + "–" + h["days_to"].astype(int).astype(str))
fig = px.bar(h, x="label", y="customers", title="Days between first and second purchase (repeat customers)")
fig.update_layout(xaxis_title=None, yaxis_title=None)
st.plotly_chart(fig, use_container_width=True)
ui.insight(f"About {pct(cu['share_second_purchase_same_day'])} of second orders happen on the <b>same day</b> as the first, which looks like split checkouts "
           "rather than loyalty. True repeat purchasing is therefore even rarer than the headline repeat rate suggests.")

ui.section("RFM segmentation")
seg = cache.analysis("rfm_segment_summary")
c1, c2 = st.columns([1, 1])
with c1:
    long = seg.melt(id_vars="segment", value_vars=["customer_share", "gmv_share"], var_name="metric", value_name="share")
    long["metric"] = long["metric"].map({"customer_share": "Share of customers", "gmv_share": "Share of observed GMV"})
    fig = px.bar(long, x="share", y="segment", color="metric", barmode="group", orientation="h", title="Segment size vs value",
                 color_discrete_sequence=[theme.SLATE, theme.NAVY])
    fig.update_layout(xaxis_tickformat=".0%", yaxis_title=None, xaxis_title=None, yaxis={"categoryorder": "total ascending"})
    st.plotly_chart(fig, use_container_width=True)
with c2:
    fig = px.scatter(seg, x="avg_recency_days", y="avg_order_value", size="customers", color="segment", size_max=55,
                     title="Recency vs average order value (bubble = customers)")
    fig.update_layout(xaxis_title="avg days since last purchase", yaxis_title="avg order value (R$)", showlegend=False)
    st.plotly_chart(fig, use_container_width=True)
tbl = seg[["segment", "customers", "customer_share", "observed_gmv", "gmv_share", "avg_order_value", "avg_orders", "avg_recency_days", "recommended_action"]]
st.dataframe(tbl, hide_index=True, use_container_width=True, column_config={
    "customer_share": st.column_config.ProgressColumn("customer share", format="percent", min_value=0, max_value=1),
    "gmv_share": st.column_config.ProgressColumn("GMV share", format="percent", min_value=0, max_value=1),
    "observed_gmv": st.column_config.NumberColumn("observed GMV (R$)", format="%,.0f"),
    "avg_order_value": st.column_config.NumberColumn("AOV (R$)", format="%.2f"),
    "avg_orders": st.column_config.NumberColumn("avg orders", format="%.2f"),
    "avg_recency_days": st.column_config.NumberColumn("avg recency (days)", format="%.0f"),
    "recommended_action": st.column_config.TextColumn("recommended action", width="large"),
})
with st.expander("How the RFM scores and segments are defined"):
    st.markdown(
        "- **Recency (R)** and **Monetary (M)**: quintile scores from 1 to 5 based on percent rank, so tied values always get the same score.\n"
        f"- **Frequency (F)**: {pct(sg['frequency_one_share'])} of customers have exactly one order, so quintiles would not work. F is a tier instead: 1, 2, or 3+ orders.\n"
        "- **Segments**: a complete rule ladder. Champions (F≥2, R≥3, M≥4) → Loyal Repeat (F≥2, R≥3) → At-Risk Repeat (F≥2) → "
        "Promising New (R≥4) → High-Value Lapsed (M≥4) → One-Time Purchasers (R=3) → Inactive.\n"
        f"- **K-Means check**: the best k was {sg['kmeans']['best_k']} (silhouette {sg['kmeans']['best_silhouette']:.2f}), with "
        f"adjusted Rand index {sg['kmeans']['adjusted_rand_index_vs_rfm_segments']:.2f} against the RFM segments. The clusters mostly separate one-time "
        "from repeat buyers, so the rule-based segments are used because they are easier to interpret.")

ui.section("Cohort retention (right-censored)")
coh = cache.table("mart_customer_cohorts").copy()
coh["cohort"] = pd.to_datetime(coh["cohort_month"]).dt.strftime("%Y-%m")
c1, c2 = st.columns([1, 3])
with c1:
    metric = st.radio("Metric", ["Monthly retention", "Cumulative repeat rate", "Cumulative GMV per customer"],
                      help="Monthly retention = share of the cohort purchasing in that month. Cumulative repeat = share with a 2nd purchase so far.")
    cohorts = sorted(coh["cohort"].unique())
    rng = st.select_slider("Cohorts", options=cohorts, value=(cohorts[0], cohorts[-1]))
    skip0 = st.checkbox("Hide month 0", value=True, help="Month 0 retention is 100% by definition.")
col = {"Monthly retention": "retention_rate", "Cumulative repeat rate": "cumulative_repeat_rate",
       "Cumulative GMV per customer": "cumulative_gmv_per_customer"}[metric]
sub = coh[(coh["cohort"] >= rng[0]) & (coh["cohort"] <= rng[1])]
if skip0 and col == "retention_rate":
    sub = sub[sub["period_number"] > 0]
mat = sub.pivot(index="cohort", columns="period_number", values=col)
sizes = coh[coh["period_number"] == 0].set_index("cohort")["cohort_size"]
with c2:
    is_money = col == "cumulative_gmv_per_customer"
    text = mat.map(lambda v: "" if pd.isna(v) else (f"{v:,.0f}" if is_money else f"{v * 100:.1f}%"))
    fig = go.Figure(go.Heatmap(z=mat.values, x=[f"M{c}" for c in mat.columns], y=[f"{i} (n={sizes.get(i, 0):,})" for i in mat.index],
                               colorscale="Blues", text=text.values, texttemplate="%{text}", textfont={"size": 9},
                               hovertemplate="cohort %{y}<br>%{x}: %{text}<extra></extra>", colorbar=dict(tickformat=",.0f" if is_money else ".1%")))
    fig.update_layout(title=f"{metric} by acquisition cohort", height=620, yaxis=dict(autorange="reversed"))
    st.plotly_chart(fig, use_container_width=True)
st.caption("Blank cells are periods that could not yet be observed before 31 Aug 2018. They are not shown as 0% retention. "
           "A customer who did not buy in a given month is not necessarily churned, because marketplace purchases are infrequent and the observation window is finite.")
w = co["weighted_retention"]
ui.insight(f"Weighted retention is {pct(w.get('month_1'), 2)} in month 1, {pct(w.get('month_3'), 2)} in month 3 and {pct(w.get('month_6'), 2)} in month 6. "
           f"By month 6, {pct(co['cumulative_repeat_rate_by_month_6_weighted'], 2)} of acquired customers had bought again. "
           "Retention is the biggest untapped growth lever.")
