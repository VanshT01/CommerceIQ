# Business Findings (technical detail)

> Source: Olist Brazilian E-Commerce Public Dataset (Kaggle, CC BY-NC-SA 4.0). Historical marketplace data (orders 2016-09 to 2018-10; analysis window 2017-01-01 to 2018-08-31). Amounts in Brazilian Reais (BRL). GMV = item price + freight of non-canceled orders and is NOT Olist's corporate revenue.

## Findings

### 1. The marketplace more than doubled year over year, but growth has levelled off.

GMV for Jan-Aug 2018 was R$ 8.593.138, compared with R$ 3.574.992 for Jan-Aug 2017 (+140.4%). Monthly GMV has stayed around R$1.0-1.16M since January 2018. August 2018 was -4.1% month over month. The busiest day was 2017-11-24 (Black Friday) with 1,166 orders, against a 2018 median of 225 per day.

### 2. Missing the promised delivery date is the factor most strongly associated with dissatisfaction in the data.

Late orders average 2.27 stars, compared with 4.29 for on-time orders. 62.4% of late orders get a 1-2 star review, against 9.2% of on-time orders (Cliff's delta -0.64, 95% CI -0.65 to -0.63). With delivery time and other factors held fixed, a late order still has 8.0x the odds of a 1-2 star review. This suggests customers react to broken promises, not only to slow delivery.

### 3. Delivery promises are padded overall but fail on long routes and in some states.

Median delivery takes 10.2 days, while the median promise is 24 days. Even so, the late rate rises from 4.2% for the closest distance decile to 11.7% for the furthest (>1,457 km straight-line). Among states with at least 1,000 orders, CE is worst (13.8%) and PR is best (4.1%). Lateness peaked at 19.0% for orders placed in 2018-03.

### 4. Customers rarely come back, so retention is the main growth opportunity.

Only 3.0% of 94,990 customers ordered more than once (customer_unique_id). Repeat buyers account for 5.7% of GMV. Weighted month-1 cohort retention is 0.48%. 31.0% of 'second orders' are placed the same day as the first, which points to split baskets rather than loyalty.

### 5. Most customer value sits with one-time buyers who have gone quiet.

97.0% of customers have a single order, so frequency cannot separate customers by quintile. The 'High-Value Lapsed' segment holds 40.2% of observed GMV. K-Means (best k=2, silhouette 0.42) mostly reproduces the one-time vs repeat split and is less interpretable, so rule-based RFM segments are used.

### 6. Sales are concentrated in a few categories and sellers.

18 of 74 categories (24.3%) produce 80% of GMV, and the top 20% of categories produce 76.4% (the 80/20 rule was checked against the data, not assumed). The top 10% of sellers produce 66.8% of GMV.

### 7. A measurable group of sellers accounts for a disproportionate share of late deliveries.

80 of 614 ranked sellers have late rates whose 95% lower bound is above the marketplace rate of 6.8%. They account for 2,016 late orders out of 16,834. Bottom-decile sellers average 3.62 stars, compared with 4.52 for the top decile. Rankings are robust to the weighting choice (Spearman >= 0.97).

## RFM segments

| Segment | Customers | Share | Observed GMV | GMV share | AOV | Avg orders | Action |
|---|---:|---:|---:|---:|---:|---:|---|
| Champions | 1,507 | 1.6% | R$ 548.038 | 3.5% | R$ 169,50 | 2.16 | Protect: early access / loyalty perks; monitor service quality for their orders closely. |
| Loyal Repeat | 339 | 0.4% | R$ 33.247 | 0.2% | R$ 48,64 | 2.02 | Grow basket size with cross-category recommendations; ask for reviews/referrals. |
| At-Risk Repeat | 1,041 | 1.1% | R$ 308.641 | 2.0% | R$ 143,08 | 2.08 | Win-back test: personalised reminder or coupon, measured with a holdout group. |
| Promising New | 36,609 | 38.5% | R$ 6.027.923 | 38.3% | R$ 164,66 | 1.00 | Second-purchase nurture within the typical repeat window (post-delivery follow-up). |
| High-Value Lapsed | 21,125 | 22.2% | R$ 6.325.374 | 40.2% | R$ 299,43 | 1.00 | Targeted reactivation in their first-purchase category; validate with a holdout test. |
| One-Time Purchasers | 11,283 | 11.9% | R$ 812.908 | 5.2% | R$ 72,05 | 1.00 | Low-cost lifecycle email; prioritise below higher-value segments. |
| Inactive | 23,086 | 24.3% | R$ 1.679.230 | 10.7% | R$ 72,74 | 1.00 | Suppress from paid re-engagement; include only in low-cost broad campaigns. |

## Delivery stage medians (days)

| Stage | Median days |
|---|---:|
| Promised (estimated) window (days) | 24.00 |
| Total purchase -> delivery (days) | 10.21 |
| Purchase -> approval (days) | 0.01 |
| Approval -> carrier (days) | 1.84 |
| Carrier -> customer (days) | 7.10 |

## Recommendations (rule-based, evidence-linked)

### R1 - Late deliveries are strongly associated with poor reviews.

- **Supporting metric:** Mean review 2.27 for late vs 4.29 for on-time orders; 62.4% of late orders get 1-2 stars vs 9.2%. Cliff's delta -0.64 (95% CI -0.65 to -0.63).
- **Sample size:** 6,378 late and 89,182 on-time reviewed orders (2017-01..2018-08).
- **Baseline:** On-time delivered orders.
- **Action:** Treat promise-date reliability as a satisfaction KPI: set realistic estimated dates on routes that are often late, and send a proactive delay message when an order is at risk.
- **Potential impact:** Fewer 1-2 star reviews. Size the benefit with a controlled test of proactive messaging.
- **Limitations:** Observational association; H2 shows it persists after observable controls but causality is not proven.

### R2 - A small set of high-volume sellers has late-delivery rates that are well above the marketplace rate.

- **Supporting metric:** 80 ranked sellers have a 95% Wilson lower bound on their late rate above the marketplace rate of 6.8%; together they account for 2,016 late orders out of 16,834 attributable deliveries.
- **Sample size:** Sellers with >= 30 attributable (single-seller) delivered orders; 614 ranked.
- **Baseline:** Marketplace late-delivery rate over the same window.
- **Action:** Review these sellers' dispatch SLAs, use their history to adjust promised delivery windows, and run a seller-improvement programme with monthly scorecard reviews.
- **Potential impact:** Lower late rate where volume is concentrated. Impact depends on how much of the lateness the seller controls versus the carrier.
- **Limitations:** Lateness may come from carriers or routes rather than seller behaviour. Multi-seller orders are excluded from attribution.

### R3 - Several high-volume categories have below-average customer satisfaction.

- **Supporting metric:** Categories with >= 1,000 orders and an average review below 4.02: Bed Bath Table (3.97, late 7.4%), Telephony (4.01, late 7.1%), Office Furniture (3.63, late 8.1%), Unknown (3.93, late 7.3%).
- **Sample size:** 16,270 orders across the listed categories.
- **Baseline:** Marketplace average review 4.12.
- **Action:** Investigate drivers per category (delivery, product quality, listing accuracy) using review text and returns data. Prioritise by GMV.
- **Potential impact:** The listed categories represent 13.9% of GMV, so better satisfaction there affects many customers.
- **Limitations:** Category review averages mix product and delivery effects. Review text is not analysed here.

### R4 - Some states have delivery lateness well above the marketplace average.

- **Supporting metric:** States with late rate > 1.5x the marketplace rate: MA (17.5%, 21.5 days), CE (13.8%, 21.2 days), BA (12.2%, 19.3 days), RJ (12.1%, 15.3 days).
- **Sample size:** 18,043 valid orders in those states.
- **Baseline:** Marketplace late rate 6.8%.
- **Action:** Recalibrate estimated delivery dates for these destinations and evaluate regional carrier or fulfilment partners. Most sellers are in SP, so distance is a structural driver.
- **Potential impact:** More reliable delivery promises for customers in under-served regions.
- **Limitations:** Straight-line distance is only a proxy for route difficulty. State aggregates hide variation within each state.

### R5 - Repeat purchasing is rare, and many high-spending one-time customers have gone quiet.

- **Supporting metric:** Only 3.0% of customers placed more than one order. The 'High-Value Lapsed' segment holds 21,125 customers (22.2%) and 40.2% of observed GMV. Median time to a second purchase is 28 days.
- **Sample size:** 94,990 customers with valid orders in the analysis window.
- **Baseline:** All customers.
- **Action:** Pilot a targeted reactivation campaign for High-Value Lapsed customers, with a randomized holdout group to measure lift (see the power calculator for sample sizes).
- **Potential impact:** Scenario only: if a campaign moved the 180-day repeat rate of this segment by +1 percentage point at the segment's average order value (R$ 299), incremental GMV would be about R$ 63.254. This is an assumption, not an observed effect.
- **Limitations:** No campaign or marketing data is available, so the lift is unknown. Repeat purchases on other channels are not observed.

### R6 - Daily demand has strong weekday patterns and event spikes that capacity plans should anticipate.

- **Supporting metric:** Selected model hgb_direct backtest WAPE 24.3% vs seasonal-naive 29.2%. Forecast peak 221 orders on 2018-09-18 (80% interval 165-329).
- **Sample size:** 608 days of history, 9 rolling backtest origins.
- **Baseline:** Seasonal-naive (same weekday last week) forecast.
- **Action:** Use the forecast and its interval for weekly staffing and carrier capacity planning, and plan separate surge capacity for Black-Friday-type events.
- **Potential impact:** Fewer capacity shortfalls during demand peaks. Value depends on current planning accuracy, which is not observed.
- **Limitations:** Forecast accuracy is about ±24% per day (WAPE). Only one Black Friday is in the history. The Sep-2018 forecast cannot be validated.

### R7 - Late-delivery risk can be ranked only modestly at approval time, and the right threshold depends on the current late rate.

- **Supporting metric:** Test PR-AUC 0.076 vs base rate 0.044; ROC-AUC 0.675. Under the hypothetical cost model the validation-chosen threshold costs 0.064 vs 0.044 with no intervention on the test period, because lateness fell from 12.9% (validation) to 4.4% (test).
- **Sample size:** 32,150 test orders.
- **Baseline:** Dummy (prior) classifier.
- **Action:** Use the score only for low-cost actions (proactive messaging), monitor drift monthly, and add carrier and tracking events before using it for costly interventions.
- **Potential impact:** Gives a way to focus attention on risky orders. Not yet strong enough to automate costly decisions.
- **Limitations:** Strong temporal drift. Carrier data is missing. The costs are hypothetical.
