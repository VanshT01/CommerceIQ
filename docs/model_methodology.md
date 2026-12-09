# Model Methodology

Results, metrics and plots are generated into `reports/model_evaluation.md` and `ml/artifacts/*/`. This file
documents the **design**. No number here is the source of truth; the artifacts are.

## Model A: late-delivery risk classifier (`ml/late_delivery.py`)

**Business use.** When an order is approved, estimate the probability that it arrives after the promised date,
so operations can send proactive communication or check the seller's dispatch.

**Prediction time and leakage control.** Features use only information available at approval time:
- order basket: items value (log), item count, freight, freight ratio, weight, category group;
- geography: customer and seller state, same-state flag, seller→customer straight-line distance;
- promise: promised delivery window in days; purchase month and weekday; approval delay;
- **seller history**: prior delivered orders and smoothed prior late rate. These count only orders
  **delivered strictly before this order's purchase timestamp** (`merge_asof`, `allow_exact_matches=False`).
  An order that was purchased earlier but has not yet been delivered is unknown at prediction time and is not counted;
- **regional recent history**: late rate of deliveries to the customer's state completed in the previous 30 days;
- rates are smoothed toward a prior (7%, weight 10) so new sellers do not get extreme values.

Excluded: anything observed after approval (carrier hand-off date, delivery date, review, final status).
`tests/unit/test_ml_leakage_and_splits.py` checks the strictly-before rule on synthetic data.

**Label and population.** `is_late` = delivered date > estimated date. Only orders with an observed outcome are
labelled. Canceled or unavailable orders, and orders not yet delivered at the snapshot (censored), are excluded.

**Validation design (chronological).**

| Split | Purchase window | Role |
|---|---|---|
| Train | 2017-01 → 2017-11 | fit |
| Embargo | 2017-12 | gap, so labels (delivered up to weeks later) cannot overlap validation features |
| Validation | 2018-01 → 2018-03 | model selection, threshold choice, permutation importance |
| Test | 2018-04 → 2018-08 | reported once, never used for any choice |

**Candidates.** Dummy classifier predicting the training prior (baseline); logistic regression (one-hot +
standardised, C=0.5); random forest (300 trees, min leaf 20); HistGradientBoosting (lr 0.05, 300 iterations, L2 1.0). The winner is selected by **validation PR-AUC**. That metric suits a
rare positive class, and ROC-AUC is reported alongside it.

**Threshold.** Chosen on validation by minimising a **hypothetical** expected cost per order: missed late = 1.0;
intervention = 0.15; the intervention prevents 50% of the late-order cost. The costs are relative units, not BRL,
and are clearly labelled assumptions.

**Evaluation.** ROC-AUC, PR-AUC versus the base rate, Brier score, calibration curve, confusion matrix at the
threshold, expected cost against no intervention, permutation importance, and error analysis by customer region,
seller history volume, distance band and category.

**Honest result.** Lateness rates moved sharply: training (2017) ~5%, validation (Q1 2018, a period of delivery
disruption) ~13%, test (Apr-Aug 2018) ~4%. The model ranks risk better than chance on test, but a threshold tuned
in a high-lateness quarter flags too many orders in a calm one. Under the hypothetical cost model it does not beat
"do nothing" on test. A model that scored better on test was **not** retroactively selected. Recommendation: monitor
the base rate, re-tune the threshold on recent data, and add carrier and capacity signals.

## Model B: daily demand forecast (`ml/demand_forecasting.py`)

**Target.** Daily valid orders, 2017-01-01 → 2018-08-31. Horizon 28 days.

**Models.** naive-last; seasonal naive (weekly); damped Holt-Winters ETS (additive weekly seasonality); direct
HistGradientBoosting with calendar features (weekday, month, national holidays, Black Friday week, commercial
events) and **lags of at least the horizon**, so every feature is known at the forecast origin.

**Backtest.** Rolling origin: one origin every 28 days from 2018-01-01, plus a final origin aligned with the
series end. Each model refits on history strictly before the origin (unit-tested). Metrics are MAE, RMSE, WAPE
and bias, overall and by horizon week. Selection is by overall MAE. Improvement is reported against seasonal naive.

**Intervals.** Empirical 80% intervals from the selected model's backtest residual quantiles, by horizon week.
Coverage measured on the same residuals is in-sample and therefore optimistic. This is stated wherever it appears.

**Limitations.** Under two years of history means one Black Friday in the training data. There are no promotion,
price or marketing inputs. The May 2018 truckers' strike is a regime shift the model does not know about.
Forecasts are for capacity planning, not financial commitments.

## Reproducibility

Fixed seeds; `metadata.json` stores the model version, training timestamp, dataset version (raw-file checksums),
hyperparameters, feature list, splits and library versions. `python -m ml.train --model all` reproduces
everything from the warehouse.
