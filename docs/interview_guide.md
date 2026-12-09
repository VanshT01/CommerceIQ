# Interview Guide

Study notes for discussing CommerceIQ in DA / DS / DE / AE / BI / MLE / product-analytics interviews. Numbers quoted
here come from the generated reports (`reports/*.md`). Re-check them after re-running the pipeline.

## 30-second pitch
"I built CommerceIQ, an end-to-end analytics platform on about 100k real orders from Olist, a Brazilian marketplace.
Raw CSVs are validated with quarantine and audit tables, loaded idempotently into Postgres, and modelled with dbt into
a tested star schema and 13 marts. Airflow orchestrates it. On top of that I ran the business analysis, hypothesis
tests and two ML models with chronological validation, and shipped it through a Streamlit app, Tableau extracts and an
Excel report. The headline finding: missing the promised delivery date is the factor most strongly associated with bad
reviews, about 8x the odds of a 1-2 star review after controls. Retention is the main growth gap: only 3% of customers
ever buy twice."

## 5-minute demo script

| Time | Show | Say |
|---|---|---|
| 0:00-0:30 | README headline table, architecture diagram | Scope, real data, BRL, historical. Every number is generated, none hand-typed |
| 0:30-1:15 | `docs/images/dbt_lineage.png`, `make help` | Raw → staging → intermediate → star schema → marts. Constraints, 160+ tests, incremental facts. One command runs everything; Airflow runs the same steps |
| 1:15-2:00 | App: **Executive Overview** | GMV +140% Jan-Aug YoY but flat in 2018. Grey bars = incomplete months, excluded from growth. Change a filter and explain the item-level rule in the banner |
| 2:00-2:45 | **Logistics** → delivery-vs-promise charts | Median 10 days against a 24-day promise, yet lateness rises with distance and spiked in March 2018. Reviews fall off a cliff once an order is late |
| 2:45-3:30 | **Customer Intelligence** → cohort heatmap | 97% one-time buyers. Blank cells are censored, not 0%. Same-day "repeat" orders are split checkouts. RFM segments come with actions |
| 3:30-4:30 | **Predictive** → model card + what-if | Leakage-safe features and an embargoed split. Honest result: modest skill, and the threshold doesn't transfer because of drift, which I show instead of hiding. The forecast beats seasonal naive by 17% MAE in a rolling backtest |
| 4:30-5:00 | **Data Quality & Statistics** | 0 rejected rows but 260k flagged anomalies, audit trail of the Airflow runs, effect sizes not just p-values. Close: what I'd do next |

## Questions and answers

### Data engineering
1. **How is ingestion idempotent?** Each source file is checksummed. If that checksum is already loaded successfully it is skipped. On a forced load, rows are COPYed into a temp table, then `INSERT … ON CONFLICT DO UPDATE … WHERE (cols) IS DISTINCT FROM (excluded cols)` writes only changed rows, and an anti-join deletes rows that disappeared. A forced resync of 1.55M rows produced 0 inserts, 0 updates and 0 deletes.
2. **What happens if a load fails halfway?** Each source loads in one transaction, so any exception rolls back. An integration test injects a failure after COPY (`fail_after_copy` hook) and asserts the table is unchanged.
3. **Why read every CSV column as text?** So a failed conversion is detectable. `pd.read_csv` with dtypes would turn bad values into NaN silently. Text-first lets me quarantine the row with a reason like `invalid_float:price`.
4. **Reject vs flag?** Values that are impossible (negative price, review score 7, missing key) are quarantined. Implausible but real things (delivered before hand-off, points outside Brazil) are flagged, kept, and handled in modelling, because deleting them would bias the data.
5. **When does validation block the pipeline?** When more than 1% of a source is rejected. That suggests a broken extract rather than a few bad records.
6. **Why COPY?** I benchmarked 20k rows: COPY ran at about 260k rows/s versus about 7.8k rows/s for `executemany`, roughly 33x faster.
7. **How did you handle the geolocation table with no key?** It has 1M rows and about 26% exact duplicates, so the key is the source row number. Zip-prefix centroids use the median of in-Brazil points, which is robust to outliers.
8. **Why Parquet?** Typed, columnar and compressed (about 2x smaller here, and much faster to read for wide files). It is also a clean hand-off between validation and loading, and the format for S3/Snowflake staging.
9. **Why does Airflow run tasks in a separate venv?** Airflow pins its own SQLAlchemy and pandas versions. Running project code in `/opt/commerceiq-venv` avoids dependency conflicts. The DAG and the local runner share one list of step definitions.
10. **Tell me about an Airflow problem you hit.** One run's training task was SIGTERMed three times. There was no OOM. The worker's execution-API token expired at the 10-minute default while training ran slowly on a busy laptop. I diagnosed it from the task logs, set `jwt_expiration_time=3600`, and the next run passed. The failure callback had correctly marked the run failed in my audit table.

### Analytics engineering / dbt
11. **Why staging, intermediate and marts?** Staging is a 1:1 cleaned source. Intermediate holds reusable business logic at a declared grain. Facts and dims form the star schema. Marts are consumer-shaped. Each layer has tests for its grain.
12. **What is join fan-out and how did you prevent it?** Joining an order to its items and its payments multiplies rows, so GMV gets double-counted. I pre-aggregate items, payments and reviews to order grain before joining, and a singular test asserts that order GMV equals the item sum.
13. **What is a customer?** `customer_unique_id`. Olist issues a new `customer_id` per order. Counting it overstates customers by about 3.5% and would make every customer look new, so repeat rate would be 0%.
14. **Why is the review the "latest answered" one?** `review_id` is not unique: 789 IDs cover several orders, and some orders have several reviews. I keyed reviews on (review_id, order_id) and picked one deterministic review per order.
15. **How do incremental models work here?** `delete+insert` on order keys with a 45-day lookback, so late-arriving delivery dates and reviews get updated. I replayed three chronological batches and matched the full refresh exactly.
16. **Why database constraints if dbt already tests?** Tests detect problems after a build. Constraints prevent bad writes and document the model for BI tools. FKs are `DEFERRABLE` so incremental delete+insert works inside a transaction.
17. **How did you choose indexes?** From access paths: customer lookup, date range, state×month, seller drill-down. EXPLAIN ANALYZE showed about 10-300x faster on selective queries, and no change on a full-table aggregate, so I didn't index for that.
18. **What is in your executive KPI mart?** One row per scope: the analysis window, full history, last complete month, the prior month and the same month last year. Comparisons are defined once in SQL instead of in each dashboard.

### Business analysis / BI
19. **Why is the analysis window Jan 2017-Aug 2018?** 2016 is sparse (a few hundred orders) and Sep/Oct 2018 are truncated. Months are flagged automatically (partial coverage or under 10% of median volume), and growth is only computed between reliable months.
20. **GMV vs revenue?** GMV is item price plus freight of non-canceled orders. Olist's revenue would be commissions, which the data doesn't contain, so I never call it revenue.
21. **Most important finding?** Broken delivery promises. Late orders average 2.27 stars against 4.29, and 62% of late orders get 1-2 stars against 9%. After controlling for delivery duration and order characteristics, being late still has about 8x the odds of a low review.
22. **Is the 80/20 rule true here?** I measured it: 18 of 74 categories (24%) make 80% of GMV, and the top 10% of sellers make 67%.
23. **How did you segment customers?** RFM, with R and M as percent-rank quintiles. F is tiers 1/2/3+ because 97% of customers have one order, so quintiles would be meaningless. A 7-segment rule ladder sits on top. I tried K-Means: k=2 won on silhouette and mostly split one-time from repeat buyers, so I kept RFM for interpretability.
24. **How did you handle right-censoring in cohorts?** Cells that couldn't be observed before Aug 2018 aren't generated, so they show blank instead of 0%. Repeat comparisons use a fixed 180-day window so recent customers aren't penalised.
25. **How do you rank sellers fairly?** Only single-seller orders count for attribution, and a seller needs at least 30 delivered orders to be ranked. The score is a composite of percentile ranks. Wilson intervals flag sellers whose late rate is significantly above the marketplace rate. A weight-sensitivity check gives Spearman of at least 0.97 against the base ranking.
26. **How do dashboard filters avoid misleading numbers?** Each filter has stated semantics: category and seller filters work at item level with a banner. Pages whose methods need full histories (cohorts, RFM, rankings, models) say the filters don't apply rather than silently computing invalid results.

### Statistics
27. **Why Mann-Whitney and not a t-test?** Review scores are ordinal 1-5 and very skewed. A t-test on means assumes interval data. I report Cliff's delta (-0.64, a large effect) with a bootstrap CI.
28. **Your p-values are tiny. So what?** With n of about 95k, nearly everything is significant. I lead with effect sizes and CIs: Cliff's delta, risk differences and odds ratios.
29. **What does the ordinal logit add?** It models the 1-5 scale properly and adjusts for confounders. The odds ratio per extra delivery day is 0.92, about 0.57 per week. Adding a late flag shows the broken promise matters beyond duration.
30. **Is lateness causing bad reviews?** I can't claim causality from observational data. Product quality, seller and region could confound it. A causal test would be an experiment, such as more conservative delivery estimates on a random subset of routes.
31. **What about multiple comparisons?** H3 compares four first-order metrics, so I used Holm correction. The first-order late flag was significant before correction (p 0.048) and not after (0.097), and I report it that way.
32. **How big would a retention experiment need to be?** From a 1.9% 180-day repeat baseline, detecting a 25% relative lift at 80% power needs about 14.5k customers per arm. The dashboard has an interactive calculator.

### Machine learning
33. **How did you prevent leakage in the late-delivery model?** Features are as of approval time. Seller and region history count only orders *delivered* strictly before this order's *purchase* timestamp (`merge_asof`, exact matches excluded). A unit test covers the edge case. Post-purchase fields are excluded.
34. **Why a chronological split with an embargo?** A random split leaks future seller behaviour into training. The December gap stops labels that arrive weeks later from overlapping the validation period.
35. **Why PR-AUC?** Only about 5% of orders are late. ROC-AUC can look good while precision is poor. PR-AUC is compared against the base rate.
36. **Your model doesn't beat "do nothing" on test. Isn't that a failure?** It ranks risk better than chance: PR-AUC 0.076 vs 0.044 base, ROC-AUC 0.675. But the late rate went 5% → 13% → 4% across periods, so a threshold tuned during the validation crisis flags too much afterwards. That is a real finding about drift. In production I'd recalibrate on a rolling window and monitor the base rate. I also didn't swap in the model that scored better on test, because that would be test-set selection.
37. **How did you choose the threshold?** By minimising a hypothetical expected-cost function on validation: missed late = 1, intervention = 0.15, 50% effective. The costs are labelled assumptions, and the cost curve is shown.
38. **How did you validate the forecast?** A rolling-origin backtest over 9 origins with a 28-day horizon. Every model refits on history before its origin. Gradient boosting with lags of at least the horizon reached WAPE 24% against 29% for seasonal naive. Damped ETS wins in week 1. The intervals are empirical residual quantiles, and their coverage is in-sample.
39. **What would you improve?** Carrier and route data for the risk model, probability calibration and threshold re-tuning on recent data, hierarchical forecasts by category or state, promotion inputs, and an A/B test of delivery-estimate policy.

### Product / behavioural
40. **If you were PM, what would you do first?** Make promise reliability a KPI. Set realistic estimates on routes that are often late (long distances, the Northeast) and send proactive delay messages. Then run a holdout-tested second-purchase campaign, since retention is the biggest gap.
41. **What did you learn?** Most of the effort is in definitions and data contracts: what a customer is, the review grain, censoring, attribution. Getting those right matters more than model choice.
42. **What would you not claim?** That the S3/Snowflake integrations ran (they're implemented and unit-tested, not executed), that GMV is revenue, or that any association is causal.

## Concepts to review before interviews
Star schema and grain; SCD types (not needed here because the source has no history); fan-out; idempotency and upserts;
transaction isolation; Postgres EXPLAIN plans (bitmap vs index scan); dbt materialisations and incremental
strategies; Airflow 3 architecture (scheduler, API server, DAG processor, task SDK); right-censoring and survival
analysis; RFM; Wilson and Newcombe intervals; Cliff's delta; ordinal logistic regression; HC3 robust errors; Holm vs
Bonferroni; statistical power; PR-AUC vs ROC-AUC; calibration and Brier score; target leakage; time-series
cross-validation; ETS and direct multi-step forecasting; WAPE vs MAPE.
