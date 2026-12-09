# Resume Bullets: CommerceIQ

Every figure below was measured in this project (see `reports/*.md`, `audit.*` tables, `ml/artifacts/*/metadata.json`).
Re-check them if the pipeline is re-run. Pick 3-4 bullets for the target role.

**CommerceIQ: E-commerce Intelligence Platform** · Python, SQL, PostgreSQL, dbt, Airflow, scikit-learn, statsmodels, Streamlit

## Data engineering / analytics engineering
- Built an idempotent ingestion pipeline for 1.55M rows across 9 Olist source files, with schema, type, domain and referential validation, quarantine with reasons, Parquet export and audit tables. A forced reload writes 0 changes; COPY loading benchmarked at about 33x the throughput of row inserts.
- Modelled a PostgreSQL star schema and 13 business marts in dbt (39 models, 160+ tests including reconciliation and fan-out guards, enforced PK/FK constraints, incremental facts). Indexes cut selective dashboard queries by 10-300x, measured with EXPLAIN ANALYZE.
- Orchestrated the 12-task pipeline in Airflow 3 with retries, timeouts and audit logging, and diagnosed a task-token expiry that killed long training tasks. CI in GitHub Actions runs the full ingest + `dbt build` on a synthetic fixture.

## Data analysis / BI
- Analysed about 98k marketplace orders (R$15.7M GMV, Jan 2017-Aug 2018): Jan-Aug GMV grew 140% YoY, 97% of customers bought only once, and 24% of categories produced 80% of GMV. These findings fed 7 evidence-linked recommendations.
- Shipped a 6-page Streamlit analytics app (warehouse and privacy-safe demo backends, explicit filter semantics, censored cohort heatmap, seller scorecard), plus Tableau extracts and a formula-driven Excel report.

## Data science / statistics
- Showed that late deliveries are associated with much worse reviews (2.27 vs 4.29 stars; Cliff's delta -0.64): adjusted odds of a 1-2 star review are 8x when late. Used Mann-Whitney, ordinal logit, HC3 OLS and Holm-corrected comparisons, and sized a hypothetical retention A/B test (about 14.5k customers per arm for a 25% lift).
- Built RFM segmentation over 95k customers and validated it against K-Means (silhouette and ARI). Ranked 614 sellers with a composite score robust to weighting (Spearman ≥ 0.97), and flagged 80 sellers with significantly elevated late rates (Wilson intervals).

## Machine learning
- Built a leakage-safe late-delivery classifier: point-in-time seller and regional history features, an embargoed chronological split, model selection on validation PR-AUC, and a cost-based threshold. Test ROC-AUC 0.675 and PR-AUC 0.076 vs a 0.044 base rate, with threshold drift diagnosed and reported rather than hidden.
- Forecast daily orders 28 days ahead with gradient boosting on calendar and horizon-safe lag features. A 9-origin rolling backtest gave WAPE 24.3% vs 29.2% for seasonal naive (17% lower MAE), with empirical 80% prediction intervals.
