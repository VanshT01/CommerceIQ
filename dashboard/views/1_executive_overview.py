import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from dashboard.components import filters, theme, ui
from dashboard.components.fmt import brl, num, pct
from dashboard.services import cache

f = filters.get()
ui.header("Executive Overview", "Marketplace scale, growth, mix and service quality · " + f.describe())

orders, items = filters.apply(f)
if orders.empty:
    ui.empty_state("No orders match these filters", "Widen the date range or clear some filters.")
    st.stop()

valid = orders[orders["is_valid_sale"]]
gmv = items.loc[items["is_valid_sale"], "item_gmv"].sum()
n_orders = valid["order_key"].nunique()
customers = valid["customer_key"].nunique()
repeat = (valid.groupby("customer_key").size() > 1).mean() if customers else float("nan")
delivered = orders[orders["delivery_status"].isin(["late", "on_time"])]
on_time = (delivered["delivery_status"] == "on_time").mean() if len(delivered) else float("nan")

ui.kpi_row([
    {"label": "Gross merchandise value", "value": brl(gmv, compact=True), "delta": "item price + freight, valid orders",
     "help_text": "GMV of non-canceled orders. Not Olist revenue: commissions/margins are not in the data."},
    {"label": "Orders", "value": num(n_orders), "delta": f"{num(len(orders) - n_orders)} canceled/unavailable in view"},
    {"label": "Unique customers", "value": num(customers), "delta": "customer_unique_id (person)"},
    {"label": "Average order value", "value": brl(gmv / n_orders if n_orders else float('nan'), 2),
     "delta": "merchandise value per order" if f.item_level else "GMV / valid orders"},
    {"label": "Repeat purchase rate", "value": pct(repeat), "delta": "2+ orders within selected period",
     "help_text": "Share of customers with more than one valid order inside the filtered period."},
    {"label": "On-time delivery", "value": pct(on_time), "delta": f"{num(len(delivered))} delivered orders",
     "direction": "up" if on_time >= 0.9 else "down"},
])
if f.item_level:
    ui.warn("Category / seller-region filters are active: merchandise value counts only matching items; "
            "order, customer and delivery metrics count orders that contain at least one matching item.")

ui.section("Monthly marketplace sales")
m = cache.table("mart_monthly_revenue").copy()
m["month"] = pd.to_datetime(m["month"])
mi = items[items["is_valid_sale"]].assign(month=lambda d: d["purchase_date"].dt.to_period("M").dt.to_timestamp())
monthly = mi.groupby("month", as_index=False)["item_gmv"].sum().merge(
    valid.assign(month=lambda d: d["purchase_date"].dt.to_period("M").dt.to_timestamp()).groupby("month", as_index=False)
    .agg(orders=("order_key", "nunique")), on="month", how="outer").merge(m[["month", "is_reliable", "comparison_note"]], on="month", how="left")
monthly["status"] = monthly["is_reliable"].map({True: "Complete month", False: "Incomplete / sparse month"}).fillna("Incomplete / sparse month")
c1, c2 = st.columns([2, 1])
with c1:
    fig = px.bar(monthly, x="month", y="item_gmv", color="status", title="GMV by purchase month (R$)",
                 color_discrete_map={"Complete month": theme.NAVY, "Incomplete / sparse month": theme.GREY},
                 hover_data={"orders": ":,", "comparison_note": True})
    fig.update_layout(yaxis_title=None, xaxis_title=None)
    st.plotly_chart(fig, use_container_width=True)
with c2:
    g = monthly.sort_values("month").copy()
    g["mom"] = g["item_gmv"].pct_change()
    rel = g["is_reliable"].eq(True)
    g.loc[~rel | ~rel.shift(fill_value=False), "mom"] = None
    fig = go.Figure(go.Bar(x=g["month"], y=g["mom"] * 100, marker_color=[theme.TEAL if (v or 0) >= 0 else theme.RED for v in g["mom"]]))
    fig.update_layout(title="Month-over-month GMV growth (%)", yaxis_title=None)
    st.plotly_chart(fig, use_container_width=True)
    st.caption("Growth is shown only when both months are complete and non-sparse (2016 and Sep–Oct 2018 are excluded).")

d = valid.groupby("purchase_date", as_index=False).agg(orders=("order_key", "nunique"))
d = d.set_index("purchase_date").asfreq("D", fill_value=0).reset_index()
d["28-day average"] = d["orders"].rolling(28, min_periods=7).mean()
fig = go.Figure([go.Scatter(x=d["purchase_date"], y=d["orders"], name="Daily orders", line=dict(width=1, color=theme.SLATE), opacity=0.6),
                 go.Scatter(x=d["purchase_date"], y=d["28-day average"], name="28-day average", line=dict(width=2.5, color=theme.NAVY))])
fig.update_layout(title="Daily order volume")
st.plotly_chart(fig, use_container_width=True)

ui.section("Mix: categories, regions, payment methods")
c1, c2, c3 = st.columns(3)
with c1:
    cat = mi.groupby("category_name", as_index=False)["item_gmv"].sum().nlargest(10, "item_gmv").sort_values("item_gmv")
    cat["share"] = cat["item_gmv"] / mi["item_gmv"].sum()
    fig = px.bar(cat, x="share", y="category_name", orientation="h", title="Top 10 categories · share of GMV",
                 hover_data={"item_gmv": ":,.0f"})
    fig.update_layout(xaxis_tickformat=".0%", yaxis_title=None, xaxis_title=None)
    st.plotly_chart(fig, use_container_width=True)
with c2:
    reg = mi.groupby("customer_region", as_index=False)["item_gmv"].sum().sort_values("item_gmv", ascending=False)
    fig = px.pie(reg, names="customer_region", values="item_gmv", hole=0.55, title="GMV by customer region")
    st.plotly_chart(fig, use_container_width=True)
with c3:
    pay = valid.groupby("primary_payment_type", as_index=False)["payment_total"].sum()
    fig = px.pie(pay, names="primary_payment_type", values="payment_total", hole=0.55, title="Payments by primary method")
    st.plotly_chart(fig, use_container_width=True)

c1, c2 = st.columns(2)
with c1:
    st_dist = orders.groupby("order_status", as_index=False).size().sort_values("size", ascending=False)
    fig = px.bar(st_dist, x="order_status", y="size", log_y=True, title="Order status distribution (log scale)")
    fig.update_layout(xaxis_title=None, yaxis_title="orders")
    st.plotly_chart(fig, use_container_width=True)
with c2:
    states = mi.groupby("customer_state", as_index=False)["item_gmv"].sum().nlargest(12, "item_gmv")
    fig = px.bar(states, x="customer_state", y="item_gmv", title="GMV by customer state (top 12, R$)")
    fig.update_layout(xaxis_title=None, yaxis_title=None)
    st.plotly_chart(fig, use_container_width=True)

ui.section("What leadership should know")
recs, err = cache.safe(cache.analysis_json, "recommendations")
if err:
    ui.empty_state("Recommendations", "Run `make analytics` and `make exports`.")
else:
    for r in recs[:4]:
        ui.insight(f"<b>{r['business_problem']}</b><br>{r['supporting_metric']}<br><i>Action:</i> {r['suggested_action']}")
    st.caption("Insights are computed for the full analysis window (unfiltered) by the rule-based recommendation engine.")
