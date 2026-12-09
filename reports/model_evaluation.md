# Model Evaluation

> Source: Olist Brazilian E-Commerce Public Dataset (Kaggle, CC BY-NC-SA 4.0). Historical marketplace data (orders 2016-09 to 2018-10; analysis window 2017-01-01 to 2018-08-31). Amounts in Brazilian Reais (BRL). GMV = item price + freight of non-canceled orders and is NOT Olist's corporate revenue.

All metrics below are read from saved evaluation artifacts (`ml/artifacts/*/metadata.json`).

## Model A - Late-delivery risk

- **Prediction time:** order approval (payment confirmed). **Target:** delivered calendar date > estimated delivery date (delivered orders only).
- **Splits (chronological):** train 2017-01-01..2017-12-01 (n=37,899, late 5.4%); validation 2018-01-01..2018-04-01 (n=20,627, late 12.9%); test 2018-04-01..2018-09-01 (n=32,150, late 4.4%). December 2017 is an embargo gap.
- **Exclusions:** Canceled/unavailable orders (never shipped) and orders without a delivery date at the data snapshot (censored outcome) are excluded. December 2017 is an embargo gap between train and validation.
- **Selected model:** `logistic_regression`, chosen by validation PR-AUC.

| Model | Split | ROC-AUC | PR-AUC | Brier |
|---|---|---:|---:|---:|
| dummy_prior | validation | 0.500 | 0.129 | 0.1178 |
| logistic_regression | validation | 0.725 | 0.286 | 0.1222 |
| random_forest | validation | 0.650 | 0.216 | 0.1128 |
| hist_gradient_boosting | validation | 0.651 | 0.223 | 0.1142 |
| dummy_prior | test | 0.500 | 0.044 | 0.0423 |
| logistic_regression | test | 0.675 | 0.076 | 0.0426 |
| random_forest | test | 0.652 | 0.068 | 0.0430 |
| hist_gradient_boosting | test | 0.714 | 0.111 | 0.0411 |

**Decision threshold 0.05**: chosen on validation by minimising a hypothetical cost model {'cost_missed_late': 1.0, 'cost_intervention': 0.15, 'intervention_effectiveness': 0.5}.

| Split | Precision | Recall | F1 | Flagged share | Expected cost/order | No-action cost/order |
|---|---:|---:|---:|---:|---:|---:|
| Validation | 0.384 | 0.149 | 0.214 | 5.0% | 0.1267 | 0.1288 |
| Test | 0.081 | 0.339 | 0.131 | 18.5% | 0.0645 | 0.0442 |

Test confusion matrix: TN 25,261 | FP 5,468 | FN 939 | TP 482.

**Interpretation.** The selected model beats the dummy baseline on validation and test PR-AUC, but its absolute skill is modest. Lateness dropped sharply between validation (2018-Q1 had a delivery crisis) and test, so the validation-chosen threshold flags too many orders on test. Under the hypothetical cost model it costs more than doing nothing there. HistGradientBoosting scored higher on test, but it was not selected, because the test set is never used for model choice. The practical conclusion is to monitor drift and re-tune the threshold on recent data before use.

Limitations: Trained on 2017 historical data; late rates shift strongly over time (validation 2018-Q1 had unusually high lateness), so calibration drifts. Carrier, route and warehouse capacity data are not available; distance is a straight-line proxy. Predictions are decision support for prioritising checks, not guarantees; costs in the threshold model are hypothetical.

## Model B - Daily demand forecast

- **Series:** daily valid (non-canceled) orders, 2017-01-01..2018-08-31 (608 days). Horizon 28 days.
- **Backtest:** rolling origin, 9 origins (2018-01-01, 2018-01-29, 2018-02-26, 2018-03-26, 2018-04-23, 2018-05-21, 2018-06-18, 2018-07-16, 2018-08-04).
- **Selected:** `hgb_direct` (backtest MAE (all origins, horizons 1-28)); MAE improvement vs seasonal naive: 16.9%.

| Model | MAE | RMSE | WAPE | Bias |
|---|---:|---:|---:|---:|
| hgb_direct | 54.0 | 71.2 | 24.3% | -13.6 |
| ets_damped | 59.5 | 82.1 | 26.8% | -13.1 |
| seasonal_naive_7 | 65.0 | 90.5 | 29.2% | -4.0 |
| naive_last | 78.6 | 101.4 | 35.4% | -41.6 |

- **Intervals:** Empirical 10th/90th percentiles of backtest errors per horizon week (80% interval); empirical coverage within the backtest 77.8% (in-sample to the backtest errors, so it is optimistic).
- Forecast for Sep 2018. The dataset's Sep/Oct 2018 records are truncated, so this forecast cannot be validated against actuals.
- Damped ETS is the most accurate model for week 1, and gradient boosting is more stable at 2-4 week horizons (see `backtest_by_horizon.parquet`).

Limitations: Only ~20 months of reliable history: yearly seasonality cannot be estimated beyond one Black Friday. Holiday effects are represented by a seed calendar; promotions and marketing spend are unobserved. Errors measured on 2018 origins only; regime changes (e.g., the May-2018 truckers' strike) are not modelled explicitly.
