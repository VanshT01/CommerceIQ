import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from dashboard.components import theme, ui
from dashboard.components.fmt import pct
from dashboard.services import cache

ui.header("Predictive Analytics", "Late-delivery risk at order approval and daily demand forecasting · all metrics read from saved evaluation artifacts")
ui.warn("Models were trained and evaluated on <b>historical</b> 2017–2018 data with chronological splits. Global filters do not apply. "
        "Predictions are decision support, not guarantees.")

tab_a, tab_b = st.tabs(["🚚 Late-delivery risk", "📈 Demand forecast"])

with tab_a:
    meta, err = cache.safe(cache.artifact_json, "late_delivery", "metadata")
    if err:
        ui.empty_state("Late-delivery model", "Run `make train`.")
    else:
        t, v = meta["test_metrics"], meta["validation_metrics"]
        ui.kpi_row([
            {"label": "Selected model", "value": meta["selected_model"].replace("_", " "), "delta": "by validation PR-AUC"},
            {"label": "Test ROC-AUC", "value": f"{t['roc_auc']:.3f}", "delta": "0.500 = random"},
            {"label": "Test PR-AUC", "value": f"{t['pr_auc']:.3f}", "delta": f"base rate {t['base_rate']:.3f}"},
            {"label": "Test Brier score", "value": f"{t['brier']:.4f}"},
            {"label": "Threshold", "value": f"{t['threshold']:.2f}", "delta": "chosen on validation"},
            {"label": "Test recall / precision", "value": f"{pct(t['recall'], 0)} / {pct(t['precision'], 0)}"},
        ])
        ui.insight(f"Lateness changed sharply between periods: {pct(meta['split_late_rates']['train'])} in training (2017), "
                   f"{pct(meta['split_late_rates']['validation'])} in validation (Q1 2018) and {pct(meta['split_late_rates']['test'])} in test (Apr–Aug 2018). "
                   "The model ranks risk better than chance, but a threshold tuned in a high-lateness period flags too many orders in a calmer one. "
                   "The threshold should be monitored and re-tuned on recent data.")

        with st.expander("🔍 Estimate late-delivery risk for an order", expanded=True):
            mdl = cache.model("late_delivery")
            dfl, cats = meta["feature_defaults"], meta["feature_categories"]
            c1, c2, c3, c4 = st.columns(4)
            cust = c1.selectbox("Customer state", cats["customer_state"], index=cats["customer_state"].index(dfl["customer_state"]))
            sell = c1.selectbox("Seller state", cats["seller_state"], index=cats["seller_state"].index(dfl["seller_state"]))
            cat = c1.selectbox("Product category", cats["category_group"], index=cats["category_group"].index(dfl["category_group"]))
            value = c2.number_input("Items value (R$)", 1.0, 10000.0, float(round(np.expm1(dfl["log_items_value"]), 2)))
            freight = c2.number_input("Freight (R$)", 0.0, 500.0, float(round(dfl["freight_value"], 2)))
            n_items = c2.number_input("Items in order", 1, 20, int(dfl["item_count"]))
            weight = c3.number_input("Total weight (kg)", 0.0, 100.0, float(round(dfl["total_weight_kg"], 2)))
            dist = c3.number_input("Seller→customer distance (km)", 0.0, 4000.0, float(round(dfl["distance_km"], 0)))
            promised = c3.number_input("Promised delivery window (days)", 1, 90, int(dfl["promised_days"]))
            seller_n = c4.number_input("Seller's prior delivered orders", 0, 5000, int(dfl["seller_prior_orders"]))
            seller_late = c4.slider("Seller's prior late rate", 0.0, 1.0, float(round(dfl["seller_prior_late_rate_smoothed"], 3)))
            region_late = c4.slider("Recent late rate in customer state (30d)", 0.0, 0.6, float(round(dfl["state_recent_late_rate"], 3)))
            month = c4.selectbox("Purchase month", list(range(1, 13)), index=int(dfl["purchase_month"]) - 1)
            row = {**dfl, "customer_state": cust, "seller_state": sell, "category_group": cat, "log_items_value": float(np.log1p(value)),
                   "freight_value": freight, "freight_ratio": freight / max(value, 1), "item_count": n_items, "total_weight_kg": weight,
                   "max_item_weight_kg": weight / n_items, "distance_km": dist, "promised_days": promised, "same_state": int(cust == sell),
                   "seller_prior_orders": seller_n, "seller_is_new": int(seller_n == 0), "seller_prior_late_rate_smoothed": seller_late,
                   "state_recent_late_rate": region_late, "purchase_month": month}
            X = pd.DataFrame([row])[meta["features"]["numeric"] + meta["features"]["categorical"]]
            p = float(mdl.predict_proba(X)[:, 1][0])
            flag = p >= t["threshold"]
            c1, c2 = st.columns([1, 2])
            c1.metric("Estimated probability of late delivery", pct(p), delta="flag for review" if flag else "below threshold",
                      delta_color="inverse" if flag else "off")
            c2.caption(f"Compared with the {pct(meta['split_late_rates']['train'])} training-period late rate. The model uses only information known when the order is "
                       "approved: basket, product, locations, the promised window, and the seller's and region's <i>past</i> delivery outcomes. "
                       "Carrier capacity, weather and strikes are not in the data. Unspecified features use training medians.", unsafe_allow_html=True)

        c1, c2 = st.columns(2)
        with c1:
            comp = cache.artifact("late_delivery", "model_comparison")
            fig = px.bar(comp, x="model", y="pr_auc", color="split", barmode="group", title="PR-AUC by model (validation vs test)",
                         color_discrete_map={"validation": theme.SLATE, "test": theme.NAVY})
            fig.update_layout(xaxis_title=None)
            st.plotly_chart(fig, use_container_width=True)
        with c2:
            cm = t["confusion_matrix"]
            z = [[cm["tn"], cm["fp"]], [cm["fn"], cm["tp"]]]
            fig = go.Figure(go.Heatmap(z=z, x=["Predicted on time", "Predicted late"], y=["Actual on time", "Actual late"], colorscale="Blues",
                                       text=[[f"{x:,}" for x in r] for r in z], texttemplate="%{text}", showscale=False))
            fig.update_layout(title=f"Confusion matrix (test, threshold {t['threshold']:.2f})", yaxis=dict(autorange="reversed"))
            st.plotly_chart(fig, use_container_width=True)
        c1, c2, c3 = st.columns(3)
        with c1:
            pr = cache.artifact("late_delivery", "curve_pr")
            fig = px.line(pr, x="recall", y="precision", title="Precision–recall curve (test)")
            fig.add_hline(y=t["base_rate"], line_dash="dash", line_color=theme.GREY, annotation_text="base rate")
            st.plotly_chart(fig, use_container_width=True)
        with c2:
            cal = cache.artifact("late_delivery", "curve_calibration")
            fig = px.line(cal, x="mean_predicted", y="observed_rate", markers=True, title="Calibration (test, quantile bins)")
            lim = float(max(cal.max().max(), 0.1))
            fig.add_trace(go.Scatter(x=[0, lim], y=[0, lim], mode="lines", line=dict(dash="dash", color=theme.GREY), name="perfect"))
            st.plotly_chart(fig, use_container_width=True)
        with c3:
            tc = cache.artifact("late_delivery", "threshold_costs")
            fig = px.line(tc, x="threshold", y="expected_cost", title="Validation expected cost vs threshold (hypothetical costs)")
            fig.add_vline(x=t["threshold"], line_dash="dash", line_color=theme.RED)
            st.plotly_chart(fig, use_container_width=True)
        c1, c2 = st.columns(2)
        with c1:
            fi = cache.artifact("late_delivery", "feature_importance").head(15).sort_values("importance_mean")
            fig = px.bar(fi, x="importance_mean", y="feature", orientation="h", error_x="importance_std",
                         title="Permutation importance (drop in validation PR-AUC)")
            fig.update_layout(yaxis_title=None)
            st.plotly_chart(fig, use_container_width=True)
        with c2:
            seg = cache.artifact("late_delivery", "segment_performance")
            dim = st.selectbox("Error analysis by", seg["dimension"].unique())
            s = seg[seg["dimension"] == dim]
            fig = go.Figure([go.Bar(x=s["segment"], y=s["late_rate"], name="Actual late rate", marker_color=theme.SLATE),
                             go.Bar(x=s["segment"], y=s["mean_predicted"], name="Mean predicted", marker_color=theme.AMBER)])
            fig.update_layout(title=f"Test performance by {dim.replace('_', ' ')}", yaxis_tickformat=".0%", barmode="group")
            st.plotly_chart(fig, use_container_width=True)
            st.dataframe(s.drop(columns="dimension").round(3), hide_index=True, use_container_width=True)
        with st.expander("Model card: methodology and limitations"):
            st.markdown(f"- **Prediction time:** {meta['prediction_timestamp']}\n- **Target:** {meta['target']}\n"
                        f"- **Splits:** {meta['splits']} (sizes {meta['split_sizes']})\n- **Exclusions:** {meta['exclusions']}\n"
                        f"- **Cost model (hypothetical):** {meta['threshold']['cost_model']}\n- **Model version:** {meta['model_version']}, "
                        f"trained {meta['trained_at'][:19]} UTC, seed {meta['random_seed']}, dataset {meta['dataset_version']}\n"
                        + "\n".join(f"- {lim}" for lim in meta["limitations"]))

with tab_b:
    fm, err = cache.safe(cache.artifact_json, "demand_forecast", "metadata")
    if err:
        ui.empty_state("Demand forecast", "Run `make train`.")
    else:
        met = pd.DataFrame(fm["metrics"])
        best = met[met["model"] == fm["selected_model"]].iloc[0]
        sn = met[met["model"] == "seasonal_naive_7"].iloc[0]
        ui.kpi_row([
            {"label": "Selected model", "value": fm["selected_model"].replace("_", " "), "delta": "lowest backtest MAE"},
            {"label": "Backtest MAE", "value": f"{best['mae']:.1f} orders/day", "delta": f"seasonal naive {sn['mae']:.1f}"},
            {"label": "Backtest WAPE", "value": pct(best["wape"]), "delta": f"seasonal naive {pct(sn['wape'])}"},
            {"label": "Improvement vs baseline", "value": pct(fm["selected_vs_seasonal_naive_mae_improvement"]), "delta": "MAE"},
            {"label": "Backtest origins", "value": str(len(fm["backtest_origins"])), "delta": f"{fm['horizon_days']}-day horizon each"},
        ])
        hist = cache.artifact("demand_forecast", "history")
        bt = cache.artifact("demand_forecast", "backtest_predictions")
        fc = cache.artifact("demand_forecast", "forecast")
        show = st.multiselect("Backtest models to overlay", met["model"].tolist(), default=[fm["selected_model"]])
        fig = go.Figure()
        h = hist[hist["date"] >= "2017-10-01"]
        fig.add_trace(go.Scatter(x=h["date"], y=h["valid_orders"], name="Actual", line=dict(color=theme.NAVY, width=1.3)))
        for i, mname in enumerate(show):
            b = bt[bt["model"] == mname]
            fig.add_trace(go.Scatter(x=b["date"], y=b["forecast"], name=f"Backtest: {mname}", line=dict(width=1.2, color=theme.SEQ[(i + 2) % 8])))
        fig.add_trace(go.Scatter(x=pd.concat([fc["date"], fc["date"][::-1]]), y=pd.concat([fc["upper_80"], fc["lower_80"][::-1]]),
                                 fill="toself", fillcolor="rgba(200,85,61,0.15)", line=dict(width=0), name="80% interval"))
        fig.add_trace(go.Scatter(x=fc["date"], y=fc["forecast"], name="Forecast (Sep 2018)", line=dict(color=theme.RED, width=2.5)))
        fig.update_layout(title="Daily valid orders: history, rolling-origin backtests and forward forecast", height=480)
        st.plotly_chart(fig, use_container_width=True)
        st.caption(fm["forecast_note"] + " " + fm["interval_method"] + ".")
        c1, c2 = st.columns(2)
        with c1:
            st.markdown("**Backtest accuracy (all origins, horizons 1–28)**")
            st.dataframe(met.round(3), hide_index=True, use_container_width=True)
            bh = cache.artifact("demand_forecast", "backtest_by_horizon")
            fig = px.line(bh, x="horizon_week", y="mae", color="model", markers=True, title="MAE by forecast horizon (weeks)")
            st.plotly_chart(fig, use_container_width=True)
        with c2:
            rs = cache.artifact("demand_forecast", "residuals")
            fig = px.histogram(rs, x="residual", nbins=40, title="Backtest residuals of the selected model (actual − forecast)")
            st.plotly_chart(fig, use_container_width=True)
            wd = cache.artifact("demand_forecast", "weekday_profile")
            fig = px.bar(wd, x="weekday", y="index_vs_mean", title="Weekday demand index (1.0 = average day)")
            fig.add_hline(y=1, line_dash="dash", line_color=theme.GREY)
            st.plotly_chart(fig, use_container_width=True)
        with st.expander("Forecast methodology and limitations"):
            st.markdown(f"- Series: {fm['target']} {fm['series_period'][0]} → {fm['series_period'][1]} ({fm['series_length_days']} days); sparse 2016 and truncated Sep/Oct 2018 excluded.\n"
                        f"- Origins: {', '.join(fm['backtest_origins'])}\n- Interval coverage in backtest: {pct(fm['interval_empirical_coverage_in_backtest'])} (optimistic, in-sample)\n"
                        + "\n".join(f"- {lim}" for lim in fm["limitations"]))
