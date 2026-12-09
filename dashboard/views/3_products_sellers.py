import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from dashboard.components import filters, theme, ui
from dashboard.components.fmt import num, pct
from dashboard.services import cache

f = filters.get()
ui.header("Products & Sellers", "Category portfolio, concentration, satisfaction and seller scorecards · " + f.describe())
orders, items = filters.apply(f)
if items.empty:
    ui.empty_state("No items match these filters", "Widen the filters.")
    st.stop()

vi = items[items["is_valid_sale"]]
ord_out = orders.set_index("order_key")[["delivery_status", "review_score"]]
oc = vi[["order_key", "category_name"]].drop_duplicates().join(ord_out, on="order_key")
cat = vi.groupby("category_name").agg(gmv=("item_gmv", "sum"), items=("item_gmv", "size"), orders=("order_key", "nunique"),
                                      avg_price=("price", "mean")).join(
    oc.groupby("category_name").agg(avg_review=("review_score", "mean"),
                                    late_rate=("delivery_status", lambda s: (s == "late").sum() / max(s.isin(["late", "on_time"]).sum(), 1)))
).reset_index().sort_values("gmv", ascending=False)
cat["gmv_share"] = cat["gmv"] / cat["gmv"].sum()
cat["cumulative_share"] = cat["gmv_share"].cumsum()
k80 = int((cat["cumulative_share"] < 0.8).sum()) + 1

ui.kpi_row([
    {"label": "Categories with sales", "value": num(len(cat))},
    {"label": "Categories for 80% of GMV", "value": f"{k80} ({pct(k80 / len(cat))})", "delta": "measured Pareto concentration"},
    {"label": "Top category share", "value": pct(cat['gmv_share'].iloc[0]), "delta": cat["category_name"].iloc[0]},
    {"label": "Items sold", "value": num(len(vi))},
])

ui.section("Category performance")
c1, c2 = st.columns([3, 2])
with c1:
    top = cat.head(15).sort_values("gmv")
    fig = px.bar(top, x="gmv", y="category_name", orientation="h", color="avg_review", color_continuous_scale="RdYlGn",
                 range_color=[3.6, 4.5], title="Top 15 categories by GMV (colour = avg review)")
    fig.update_layout(yaxis_title=None, xaxis_title="GMV (R$)")
    st.plotly_chart(fig, use_container_width=True)
with c2:
    fig = go.Figure([go.Bar(x=list(range(1, len(cat) + 1)), y=cat["gmv_share"], name="GMV share", marker_color=theme.SLATE),
                     go.Scatter(x=list(range(1, len(cat) + 1)), y=cat["cumulative_share"], name="Cumulative", yaxis="y2",
                                line=dict(color=theme.NAVY, width=2.5))])
    fig.add_hline(y=0.8, line_dash="dash", line_color=theme.GREY, yref="y2")
    fig.update_layout(title="Pareto curve (categories ranked by GMV)", yaxis=dict(tickformat=".0%"),
                      yaxis2=dict(overlaying="y", side="right", tickformat=".0%", range=[0, 1.02]), xaxis_title="category rank")
    st.plotly_chart(fig, use_container_width=True)

big = cat[cat["orders"] >= 300]
fig = px.scatter(big, x="orders", y="avg_review", size="gmv", color="late_rate", hover_name="category_name", log_x=True,
                 color_continuous_scale="OrRd", size_max=45, title="Demand vs satisfaction (categories with ≥300 orders)")
fig.add_hline(y=big["avg_review"].median(), line_dash="dot", line_color=theme.GREY)
fig.update_layout(xaxis_title="orders (log)", yaxis_title="average review")
st.plotly_chart(fig, use_container_width=True)
hd = big[(big["orders"] >= big["orders"].median()) & (big["avg_review"] < big["avg_review"].median())].sort_values("gmv", ascending=False)
if len(hd):
    ui.insight("<b>High demand, low satisfaction</b> (above-median orders, below-median review): " +
               ", ".join(f"{r.category_name} ({r.avg_review:.2f}★, late {pct(r.late_rate)})" for r in hd.head(6).itertuples()))

st.dataframe(cat, hide_index=True, use_container_width=True, column_config={
    "gmv": st.column_config.NumberColumn("GMV (R$)", format="%,.0f"),
    "avg_price": st.column_config.NumberColumn("avg item price (R$)", format="%.2f"),
    "avg_review": st.column_config.NumberColumn("avg review", format="%.2f"),
    "late_rate": st.column_config.NumberColumn("late rate", format="percent"),
    "gmv_share": st.column_config.ProgressColumn("GMV share", format="percent", min_value=0, max_value=float(cat["gmv_share"].max())),
    "cumulative_share": st.column_config.NumberColumn("cumulative share", format="percent"),
})

ui.section("Category growth and seasonality")
cm = cache.table("mart_category_monthly").copy()
cm["month"] = pd.to_datetime(cm["month"])
cm = cm[cm["is_reliable_month"]]
default = cat["category_name"].head(5).tolist()
chosen = st.multiselect("Categories to compare", sorted(cm["category_name"].unique()), default=default)
fig = px.line(cm[cm["category_name"].isin(chosen)], x="month", y="gmv", color="category_name", title="Monthly GMV by category (complete months)")
fig.update_layout(yaxis_title="GMV (R$)", xaxis_title=None)
st.plotly_chart(fig, use_container_width=True)
cp = cache.table("mart_category_performance")
g = cp.dropna(subset=["gmv_growth_jan_aug_yoy"]).sort_values("gmv_jan_aug_2018", ascending=False).head(20).sort_values("gmv_growth_jan_aug_yoy")
fig = px.bar(g, x="gmv_growth_jan_aug_yoy", y="category_label", orientation="h", title="GMV growth Jan–Aug 2018 vs Jan–Aug 2017 (top 20 categories by 2018 GMV)",
             color=g["gmv_growth_jan_aug_yoy"] >= 1, color_discrete_map={True: theme.TEAL, False: theme.SLATE})
fig.update_layout(xaxis_tickformat=".0%", yaxis_title=None, xaxis_title=None, showlegend=False)
st.plotly_chart(fig, use_container_width=True)
st.caption("Growth compares the same calendar months in each year. It is not affected by the global filters.")

ui.section("Seller scorecard")
ui.warn("The scorecard uses a fixed methodology over Jan 2017 – Aug 2018. Delivery and review metrics are attributed only on "
        "<b>single-seller orders</b>, and sellers are ranked only with ≥30 attributable delivered orders. Global filters do not apply.")
sp = cache.table("mart_seller_performance")
c1, c2, c3 = st.columns(3)
states = c1.multiselect("Seller state", sorted(sp["seller_state"].dropna().unique()))
tiers = c2.multiselect("Performance tier", ["Top 10%", "Above median", "Below median", "Bottom 10%", "Insufficient volume"],
                       default=["Top 10%", "Above median", "Below median", "Bottom 10%"])
min_orders = c3.slider("Min. attributable delivered orders", 0, 500, 30, step=10)
v = sp[sp["performance_tier"].isin(tiers) & (sp["attributable_delivered_orders"] >= min_orders)]
if states:
    v = v[v["seller_state"].isin(states)]
cols = ["seller_id", "seller_state", "performance_tier", "composite_score", "composite_rank", "orders", "gmv",
        "attributable_delivered_orders", "on_time_rate", "avg_delivery_days", "avg_review_score", "late_handoff_rate", "cancel_rate"]
st.dataframe(v.sort_values("composite_rank")[cols], hide_index=True, use_container_width=True, height=380, column_config={
    "seller_id": st.column_config.TextColumn("seller", width="small"),
    "composite_score": st.column_config.ProgressColumn("score", min_value=0, max_value=100, format="%.1f"),
    "gmv": st.column_config.NumberColumn("GMV (R$)", format="%,.0f"),
    "on_time_rate": st.column_config.NumberColumn("on-time", format="percent"),
    "late_handoff_rate": st.column_config.NumberColumn("late hand-off", format="percent"),
    "cancel_rate": st.column_config.NumberColumn("cancel rate", format="percent"),
    "avg_review_score": st.column_config.NumberColumn("avg review", format="%.2f"),
    "avg_delivery_days": st.column_config.NumberColumn("avg delivery days", format="%.1f"),
})
st.caption(f"{num(len(v))} sellers shown. Composite score = 35% on-time + 35% review + 15% carrier hand-off + 15% non-cancellation (percentile ranks).")
c1, c2 = st.columns(2)
rk = sp[sp["is_rankable"]]
with c1:
    fig = px.histogram(rk, x="on_time_rate", nbins=40, title="On-time rate distribution (ranked sellers)", color_discrete_sequence=[theme.NAVY])
    fig.update_layout(xaxis_tickformat=".0%", yaxis_title="sellers")
    st.plotly_chart(fig, use_container_width=True)
with c2:
    fig = px.scatter(rk, x="on_time_rate", y="avg_review_score", size="gmv", color="performance_tier", size_max=30,
                     title="On-time rate vs review (bubble = GMV)", hover_data=["seller_state", "orders"])
    fig.update_layout(xaxis_tickformat=".0%")
    st.plotly_chart(fig, use_container_width=True)
c1, c2 = st.columns(2)
with c1:
    sens, err = cache.safe(cache.analysis_json, "seller_weight_sensitivity")
    if not err:
        st.markdown("**Weight sensitivity** (rank agreement vs the base weights)")
        st.dataframe(pd.DataFrame([{"weighting": k, **v["weights"], "spearman_vs_base": v["spearman_vs_base"],
                                    "bottom_decile_overlap": v["bottom_decile_jaccard_vs_base"]} for k, v in sens.items()]),
                     hide_index=True, use_container_width=True)
with c2:
    el, err = cache.safe(cache.analysis, "sellers_elevated_late_rate")
    if not err:
        st.markdown(f"**{len(el)} sellers with significantly elevated late rates** (95% Wilson lower bound > marketplace rate)")
        st.dataframe(el.head(25), hide_index=True, use_container_width=True, height=260, column_config={
            "late_rate": st.column_config.NumberColumn(format="percent"),
            "late_rate_ci_low": st.column_config.NumberColumn("CI low", format="percent"),
            "late_rate_ci_high": st.column_config.NumberColumn("CI high", format="percent"),
            "gmv": st.column_config.NumberColumn(format="%,.0f")})
