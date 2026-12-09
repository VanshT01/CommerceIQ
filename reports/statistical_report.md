# Statistical Analysis Report

> Source: Olist Brazilian E-Commerce Public Dataset (Kaggle, CC BY-NC-SA 4.0). Historical marketplace data (orders 2016-09 to 2018-10; analysis window 2017-01-01 to 2018-08-31). Amounts in Brazilian Reais (BRL). GMV = item price + freight of non-canceled orders and is NOT Olist's corporate revenue.

All three analyses use observational data, so the results are associations. None of them is a randomized experiment.

## H1 - Late delivery vs review score

- **Question:** Do orders delivered after the promised date receive different review scores than on-time orders?
- **H0:** Review-score distributions are identical for late and on-time delivered orders.  **H1:** The distributions differ (two-sided).
- **Inclusion:** Delivered orders (late or on time) purchased 2017-01-01..2018-08-31 with a primary review. Late = delivered calendar date after the estimated delivery date.
- **Test:** Mann-Whitney U (ordinal outcome, no normality assumption); chi-square test of independence on the 2x5 table; Welch t-test on means as a secondary descriptive check
- **Assumptions:** Independent orders (a customer can contribute several orders - minor dependence); ordinal scale treated by ranks; heavy ties handled by tie-corrected normal approximation.

| | Late | On time |
|---|---:|---:|
| n | 6,378 | 89,182 |
| Mean score | 2.271 | 4.291 |
| Median score | 1 | 5 |
| Share 1-2 stars | 62.4% | 9.2% |

- Mann-Whitney U = 102,901,002, p = 0 (Holm-adjusted 0)
- **Cliff's delta = -0.638** (bootstrap 95% CI -0.650 to -0.625)
- Mean difference -2.021 (Welch 95% CI -2.060 to -1.981)
- Difference in 1-2 star share: 53.2% (Newcombe 95% CI 52.0% to 54.4%)
- Chi-square(4) = 16,766, Cramer's V = 0.419
- **Practical significance:** Large: Cliff's delta beyond |0.47| is conventionally 'large'. Late orders are several times more likely to receive a 1-2 star review.
- **Confounders:** Late orders differ in region, distance, category and season (e.g. Feb-Mar 2018 delivery problems); H2 adjusts for observable factors.
- **Limitations:** Observational; reviews are only observed for customers who answered the survey; lateness is relative to a promise that itself varies by route.

## H2 - Delivery duration vs review score

- **Question:** Is longer purchase-to-delivery time associated with lower review scores, after accounting for observable order, regional, category and seller factors?
- n = 95,560
- Spearman rho = -0.234 (95% CI -0.241 to -0.228)
- Ordinal logit, adjusted (log_order_value + freight_share + multi_item + multi_seller + log_seller_orders + C(customer_region) + C(seller_region) + C(category_group)): **odds ratio per extra day 0.922** (95% CI 0.921-0.924); per week 0.568
- OLS (HC3) adjusted coefficient -0.0500 stars/day (95% CI -0.0521 to -0.0480); unadjusted -0.0455; adj. R2 0.148
- Adding a late flag: late coefficient -1.516 stars; per-day coefficient falls to -0.0231. Low-review logit odds ratio for late 8.02 (95% CI 7.40-8.69).
- **Assumptions:** Proportional odds assumed for the ordinal model (checked indirectly with the binary low-review logit); HC3 robust SEs for OLS; linear effect of days.
- **Practical significance:** The adjusted association is modest per day but cumulative: a week of extra delivery time shifts reviews substantially, and lateness relative to promise dominates.
- **Confounders:** Unobserved: product quality, seller communication, carrier, customer expectations, item condition on arrival.
- **Limitations:** Observational associations only; reviews may be written before/after delivery for some orders; only customers who responded are included.

## H3 - Repeat vs one-time customers

- **Design:** Customers with a first purchase 2017-01-01..2018-02-28, so every customer has >= 6 months of follow-up before 2018-08-31. Outcome measured in a FIXED 180-day window (second purchase 1-180 days after the first) to remove time-at-risk / observation-window bias. Lifetime spend comparisons are deliberately NOT used as evidence because repeat buyers mechanically have higher lifetime spend.
- Customers: 56,337; repeaters within 180 days: 1,068 (1.90%)
- Multiple comparisons: Holm-Bonferroni across the 4 tests in this family.

| First-order metric | Repeaters | Non-repeaters | Effect (95% CI) | p | Holm p | Significant |
|---|---:|---:|---|---:|---:|---|
| first_order_review_score | median 5.00 | median 5.00 | Cliff's d 0.052 (0.014 to 0.080) | 0.00109 | 0.00327 | yes |
| first_order_value | median 105.28 | median 103.86 | Cliff's d -0.006 (-0.029 to 0.043) | 0.723 | 0.723 | no |
| first_order_delivery_days | median 10.56 | median 11.36 | Cliff's d -0.067 (-0.111 to -0.035) | 0.000205 | 0.000821 | yes |
| first_order_late | 5.1% | 6.7% | risk diff -1.5% (-2.7% to -0.0%) | 0.0483 | 0.0967 | no |

- **Practical significance:** Absolute repeat rates are very low (~1-2% in 180 days) so even significant differences translate into small absolute numbers of customers.
- **Confounders:** Category mix (some categories are naturally re-purchased), region, seasonality of first purchase, marketing exposure (unobserved).
- **Limitations:** Repeat purchases may happen through other channels or other marketplaces; customer_unique_id may not capture all identities; low event count.

## Hypothetical experiment sizing

This is a hypothetical design. The dataset contains no randomized experiments.

| Baseline 180-day repeat rate | Relative lift | Target | n per arm (alpha 0.05, power 0.8) |
|---:|---:|---:|---:|
| 1.90% | 10% | 2.09% | 85,168 |
| 1.90% | 25% | 2.37% | 14,543 |
| 1.90% | 50% | 2.84% | 4,002 |
