# CommerceIQ - Executive Summary

> Source: Olist Brazilian E-Commerce Public Dataset (Kaggle, CC BY-NC-SA 4.0). Historical marketplace data (orders 2016-09 to 2018-10; analysis window 2017-01-01 to 2018-08-31). Amounts in Brazilian Reais (BRL). GMV = item price + freight of non-canceled orders and is NOT Olist's corporate revenue.

_Generated 2026-12-09 from pipeline outputs._

## Headline numbers (Jan 2017 - Aug 2018)

| Metric | Value |
|---|---:|
| Gross merchandise value (GMV) | R$ 15.683.707 |
| Valid (non-canceled) orders | 97,910 |
| Unique customers | 94,707 |
| Average order value | R$ 160,18 |
| Customers with 2+ orders | 3.0% |
| On-time delivery rate | 93.2% |
| Average review score | 4.12 / 5 |

## Key findings

**1. The marketplace more than doubled year over year, but growth has levelled off.** GMV for Jan-Aug 2018 was R$ 8.593.138, compared with R$ 3.574.992 for Jan-Aug 2017 (+140.4%). Monthly GMV has stayed around R$1.0-1.16M since January 2018. August 2018 was -4.1% month over month. The busiest day was 2017-11-24 (Black Friday) with 1,166 orders, against a 2018 median of 225 per day.

**2. Missing the promised delivery date is the factor most strongly associated with dissatisfaction in the data.** Late orders average 2.27 stars, compared with 4.29 for on-time orders. 62.4% of late orders get a 1-2 star review, against 9.2% of on-time orders (Cliff's delta -0.64, 95% CI -0.65 to -0.63). With delivery time and other factors held fixed, a late order still has 8.0x the odds of a 1-2 star review. This suggests customers react to broken promises, not only to slow delivery.

**3. Delivery promises are padded overall but fail on long routes and in some states.** Median delivery takes 10.2 days, while the median promise is 24 days. Even so, the late rate rises from 4.2% for the closest distance decile to 11.7% for the furthest (>1,457 km straight-line). Among states with at least 1,000 orders, CE is worst (13.8%) and PR is best (4.1%). Lateness peaked at 19.0% for orders placed in 2018-03.

**4. Customers rarely come back, so retention is the main growth opportunity.** Only 3.0% of 94,990 customers ordered more than once (customer_unique_id). Repeat buyers account for 5.7% of GMV. Weighted month-1 cohort retention is 0.48%. 31.0% of 'second orders' are placed the same day as the first, which points to split baskets rather than loyalty.

**5. Most customer value sits with one-time buyers who have gone quiet.** 97.0% of customers have a single order, so frequency cannot separate customers by quintile. The 'High-Value Lapsed' segment holds 40.2% of observed GMV. K-Means (best k=2, silhouette 0.42) mostly reproduces the one-time vs repeat split and is less interpretable, so rule-based RFM segments are used.

**6. Sales are concentrated in a few categories and sellers.** 18 of 74 categories (24.3%) produce 80% of GMV, and the top 20% of categories produce 76.4% (the 80/20 rule was checked against the data, not assumed). The top 10% of sellers produce 66.8% of GMV.

**7. A measurable group of sellers accounts for a disproportionate share of late deliveries.** 80 of 614 ranked sellers have late rates whose 95% lower bound is above the marketplace rate of 6.8%. They account for 2,016 late orders out of 16,834. Bottom-decile sellers average 3.62 stars, compared with 4.52 for the top decile. Rankings are robust to the weighting choice (Spearman >= 0.97).

## Recommended actions

| # | Area | Action | Evidence | Caveat |
|---|---|---|---|---|
| R1 | Logistics / CX | Treat promise-date reliability as a satisfaction KPI: set realistic estimated dates on routes that are often late, and send a proactive delay message when an order is at risk. | Mean review 2.27 for late vs 4.29 for on-time orders; 62.4% of late orders get 1-2 stars vs 9.2%. Cliff's delta -0.64 (95% CI -0.65 to -0.63). | Observational association; H2 shows it persists after observable controls but causality is not proven. |
| R2 | Marketplace / Sellers | Review these sellers' dispatch SLAs, use their history to adjust promised delivery windows, and run a seller-improvement programme with monthly scorecard reviews. | 80 ranked sellers have a 95% Wilson lower bound on their late rate above the marketplace rate of 6.8%; together they account for 2,016 late orders out of 16,834 attributable deliveries. | Lateness may come from carriers or routes rather than seller behaviour. Multi-seller orders are excluded from attribution. |
| R3 | Category management | Investigate drivers per category (delivery, product quality, listing accuracy) using review text and returns data. Prioritise by GMV. | Categories with >= 1,000 orders and an average review below 4.02: Bed Bath Table (3.97, late 7.4%), Telephony (4.01, late 7.1%), Office Furniture (3.63, late 8.1%), Unknown (3.93, late 7.3%). | Category review averages mix product and delivery effects. Review text is not analysed here. |
| R4 | Logistics | Recalibrate estimated delivery dates for these destinations and evaluate regional carrier or fulfilment partners. Most sellers are in SP, so distance is a structural driver. | States with late rate > 1.5x the marketplace rate: MA (17.5%, 21.5 days), CE (13.8%, 21.2 days), BA (12.2%, 19.3 days), RJ (12.1%, 15.3 days). | Straight-line distance is only a proxy for route difficulty. State aggregates hide variation within each state. |
| R5 | CRM / Marketing | Pilot a targeted reactivation campaign for High-Value Lapsed customers, with a randomized holdout group to measure lift (see the power calculator for sample sizes). | Only 3.0% of customers placed more than one order. The 'High-Value Lapsed' segment holds 21,125 customers (22.2%) and 40.2% of observed GMV. Median time to a second purchase is 28 days. | No campaign or marketing data is available, so the lift is unknown. Repeat purchases on other channels are not observed. |
| R6 | Operations planning | Use the forecast and its interval for weekly staffing and carrier capacity planning, and plan separate surge capacity for Black-Friday-type events. | Selected model hgb_direct backtest WAPE 24.3% vs seasonal-naive 29.2%. Forecast peak 221 orders on 2018-09-18 (80% interval 165-329). | Forecast accuracy is about ±24% per day (WAPE). Only one Black Friday is in the history. The Sep-2018 forecast cannot be validated. |
| R7 | Data science | Use the score only for low-cost actions (proactive messaging), monitor drift monthly, and add carrier and tracking events before using it for costly interventions. | Test PR-AUC 0.076 vs base rate 0.044; ROC-AUC 0.675. Under the hypothetical cost model the validation-chosen threshold costs 0.064 vs 0.044 with no intervention on the test period, because lateness fell from 12.9% (validation) to 4.4% (test). | Strong temporal drift. Carrier data is missing. The costs are hypothetical. |

All findings are associations in historical observational data. They show where to look and what to test, not proven causal effects. Monetary impacts are labelled scenario estimates where they appear.
