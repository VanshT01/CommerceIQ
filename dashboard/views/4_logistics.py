import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from dashboard.components import filters, theme, ui
from dashboard.components.fmt import num, pct
from dashboard.services import cache

f = filters.get()
ui.header("Logistics & Operations", "Delivery speed, promise reliability, regional performance and freight · " + f.describe())
orders, items = filters.apply(f)
d = orders[orders["delivery_status"].isin(["late", "on_time"])].copy()
if d.empty:
    ui.empty_state("No delivered orders match these filters", "Widen the filters.")
    st.stop()
d["late"] = d["delivery_status"] == "late"

ui.kpi_row([
    {"label": "Delivered orders", "value": num(len(d))},
    {"label": "On-time rate", "value": pct(1 - d["late"].mean()), "direction": "up"},
    {"label": "Late-delivery rate", "value": pct(d["late"].mean()), "direction": "down",
     "help_text": "Delivered calendar date after the estimated (promised) delivery date."},
    {"label": "Median delivery time", "value": f"{d['delivery_days'].median():.1f} days", "delta": f"mean {d['delivery_days'].mean():.1f}"},
    {"label": "Median promised window", "value": f"{d['promised_days'].median():.0f} days"},
    {"label": "Avg days late (late orders)", "value": f"{d.loc[d['late'], 'days_late'].mean():.1f}"},
])

ui.section("Regional delivery performance")
st_ = d.groupby(["customer_state", "customer_region"], as_index=False).agg(
    orders=("order_key", "size"), late_rate=("late", "mean"), avg_days=("delivery_days", "mean"),
    avg_freight=("freight_value", "mean"), avg_review=("review_score", "mean"), distance_km=("distance_km", "mean"))
cent, err = cache.safe(cache.analysis, "state_centroids")
c1, c2 = st.columns([3, 2])
with c1:
    if err:
        ui.empty_state("State map", "Run `make analytics`.")
    else:
        mp = st_.merge(cent, left_on="customer_state", right_on="state_code")
        fig = px.scatter_geo(mp, lat="lat", lon="lon", size="orders", color="late_rate", hover_name="customer_state",
                             hover_data={"orders": ":,", "late_rate": ":.1%", "avg_days": ":.1f", "lat": False, "lon": False},
                             color_continuous_scale="OrRd", size_max=45, title="Late-delivery rate by customer state (bubble = orders)")
        fig.update_geos(fitbounds="locations", showcountries=True, countrycolor="#C9CED6", showland=True, landcolor="#F1F3F6",
                        showocean=False, projection_type="mercator")
        fig.update_layout(height=520, coloraxis_colorbar=dict(tickformat=".0%"))
        st.plotly_chart(fig, use_container_width=True)
        st.caption("State-level aggregates plotted at customer-weighted state centroids. No individual locations are shown.")
with c2:
    s2 = st_[st_["orders"] >= 100].sort_values("late_rate")
    fig = px.bar(s2, x="late_rate", y="customer_state", orientation="h", color="customer_region", title="Late rate by state (≥100 delivered orders)")
    fig.update_layout(xaxis_tickformat=".0%", yaxis_title=None, height=520,
                      legend=dict(orientation="h", y=-0.1, x=0, xanchor="left", yanchor="top"))
    st.plotly_chart(fig, use_container_width=True)

c1, c2 = st.columns(2)
with c1:
    sel = d.groupby("seller_state", as_index=False).agg(orders=("order_key", "size"), late_rate=("late", "mean"), avg_days=("delivery_days", "mean"))
    sel = sel[sel["orders"] >= 100].sort_values("late_rate", ascending=False)
    fig = px.bar(sel, x="seller_state", y="late_rate", title="Late rate by (primary) seller state", hover_data={"orders": ":,"})
    fig.update_layout(yaxis_tickformat=".0%", xaxis_title=None)
    st.plotly_chart(fig, use_container_width=True)
with c2:
    fig = px.histogram(d[d["delivery_days"] <= 60], x="delivery_days", color="delivery_status", nbins=60, barmode="overlay",
                       title="Delivery duration distribution (days, ≤60)", color_discrete_map={"on_time": theme.TEAL, "late": theme.RED})
    st.plotly_chart(fig, use_container_width=True)

ui.section("Promise reliability over time and by distance")
c1, c2 = st.columns(2)
with c1:
    mt = d.assign(month=d["purchase_date"].dt.to_period("M").dt.to_timestamp()).groupby("month", as_index=False).agg(
        late_rate=("late", "mean"), delivery=("delivery_days", "mean"), promised=("promised_days", "mean"))
    fig = go.Figure([go.Bar(x=mt["month"], y=mt["late_rate"], name="Late rate", marker_color=theme.RED, opacity=0.75),
                     go.Scatter(x=mt["month"], y=mt["delivery"], name="Avg delivery days", yaxis="y2", line=dict(color=theme.NAVY)),
                     go.Scatter(x=mt["month"], y=mt["promised"], name="Avg promised days", yaxis="y2", line=dict(color=theme.AMBER, dash="dash"))])
    fig.update_layout(title="Monthly late rate vs actual and promised delivery time", yaxis=dict(tickformat=".0%"),
                      yaxis2=dict(overlaying="y", side="right", title="days"))
    st.plotly_chart(fig, use_container_width=True)
with c2:
    dd = d.dropna(subset=["distance_km"]).copy()
    dd["distance_band"] = pd.cut(dd["distance_km"], [-1, 100, 300, 600, 1000, 1500, 2500, 5000],
                                 labels=["<100", "100-300", "300-600", "600-1000", "1000-1500", "1500-2500", "2500+"])
    db = dd.groupby("distance_band", observed=True, as_index=False).agg(orders=("order_key", "size"), late_rate=("late", "mean"),
                                                                       avg_days=("delivery_days", "mean"))
    fig = px.bar(db, x="distance_band", y="late_rate", hover_data={"orders": ":,", "avg_days": ":.1f"},
                 title="Late rate by seller→customer straight-line distance (km)")
    fig.update_layout(yaxis_tickformat=".0%", xaxis_title="km (zip-prefix centroids; not route distance)")
    st.plotly_chart(fig, use_container_width=True)

ui.section("Freight")
c1, c2 = st.columns(2)
fr = orders[orders["is_valid_sale"] & (orders["items_value"] > 0)].copy()
fr["freight_ratio"] = fr["freight_value"] / fr["items_value"]
with c1:
    fs = fr.groupby("customer_state", as_index=False).agg(avg_freight=("freight_value", "mean"), freight_ratio=("freight_ratio", "median"),
                                                          orders=("order_key", "size"))
    fs = fs[fs["orders"] >= 100].sort_values("avg_freight", ascending=False)
    fig = px.bar(fs, x="customer_state", y="avg_freight", color="freight_ratio", color_continuous_scale="Blues",
                 title="Average freight per order by state (colour = median freight/item value)")
    fig.update_layout(yaxis_title="R$", xaxis_title=None, coloraxis_colorbar=dict(tickformat=".0%"))
    st.plotly_chart(fig, use_container_width=True)
with c2:
    sample = fr.dropna(subset=["distance_km"]).sample(min(5000, len(fr)), random_state=1)
    fig = px.scatter(sample, x="distance_km", y="freight_value", opacity=0.25, title="Freight vs distance (5,000-order sample)",
                     color_discrete_sequence=[theme.SLATE])
    fig.update_layout(yaxis_title="freight (R$)", xaxis_title="km", yaxis_range=[0, 150])
    st.plotly_chart(fig, use_container_width=True)

ui.section("Delivery experience and reviews")
rv = d.dropna(subset=["review_score"]).copy()
rv["days_vs_promise"] = rv["delivery_days"] - rv["promised_days"]
rv["bucket"] = pd.cut(rv["days_vs_promise"], [-200, -14, -7, 0, 3, 7, 14, 200],
                      labels=["14+ early", "7-14 early", "0-7 early", "0-3 late", "3-7 late", "7-14 late", "14+ late"])
rb = rv.groupby("bucket", observed=True, as_index=False).agg(orders=("order_key", "size"), avg_review=("review_score", "mean"),
                                                           low_share=("review_score", lambda s: (s <= 2).mean()))
c1, c2 = st.columns(2)
with c1:
    fig = px.bar(rb, x="bucket", y="avg_review", text=rb["avg_review"].round(2), title="Average review by delivery vs promise",
                 color="avg_review", color_continuous_scale="RdYlGn", range_color=[1.5, 4.5], hover_data={"orders": ":,"})
    fig.update_layout(yaxis_range=[1, 5], xaxis_title="actual minus promised days", coloraxis_showscale=False)
    st.plotly_chart(fig, use_container_width=True)
with c2:
    fig = px.bar(rb, x="bucket", y="low_share", title="Share of 1–2 star reviews by delivery vs promise", color_discrete_sequence=[theme.RED])
    fig.update_layout(yaxis_tickformat=".0%", xaxis_title="actual minus promised days")
    st.plotly_chart(fig, use_container_width=True)
stages, err = cache.safe(cache.analysis, "delivery_stage_durations")
if not err:
    st.markdown("**Fulfilment stage durations** (delivered orders, analysis window, unfiltered)")
    st.dataframe(stages.round(2), hide_index=True, use_container_width=True)
