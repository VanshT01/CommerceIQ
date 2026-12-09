# Metric Definitions

Each metric is defined once in dbt SQL, and every consumer (Streamlit, Tableau, Excel, reports) reads the same
columns. Window: **analysis window = 2017-01-01 to 2018-08-31** unless stated otherwise. Months before 2017 are
sparse and Sep/Oct 2018 are truncated, so they are flagged and never used in growth comparisons. Currency: BRL.

| Metric | Definition | Grain / source | Notes and pitfalls avoided |
|---|---|---|---|
| **Valid sale** | `order_status not in ('canceled','unavailable')` | `fact_orders.is_valid_sale` | Status as of the dataset snapshot |
| **GMV** | Σ(item `price` + `freight_value`) over valid-sale orders | `fact_order_items`, rolled up to `fact_orders.order_gmv` | Marketplace merchandise value, **not Olist revenue** (commissions are not in the data) |
| **Item sales value** | Σ `price` (no freight) | item | Used for category mix |
| **Payments observed** | Σ `payment_value` | `fact_payments` | Differs slightly from GMV (vouchers, interest on instalments) |
| **Orders** | count of distinct `order_id` that are valid sales | order | |
| **AOV** | GMV / valid orders | order | |
| **Customer** | distinct `customer_unique_id` | `dim_customers` | `customer_id` is generated per order; counting it inflates customers by about 3.5% and makes every customer look new |
| **New vs returning customer (month)** | New = first valid purchase in that month | `int_customers__order_history` | |
| **Repeat customer rate** | customers with ≥2 valid orders / customers | person | Also reported for customers observed ≥180 days (controls for time at risk) |
| **Days to second purchase** | first → second valid order | person | About 31% happen the same day (likely split checkouts), which is reported separately |
| **Cohort retention (month k)** | distinct cohort customers with a valid order in month k / cohort size | `mart_customer_cohorts` | Cells after 2018-08 are **not generated** (right-censoring), so they are never shown as 0% |
| **Cumulative repeat rate** | share of the cohort with a second purchase by month k | cohort | |
| **RFM** | R, M = quintiles of percent_rank (tie-safe); F = tier 1 / 2 / 3+ | `mart_customer_rfm` | Reference date 2018-09-01. F cannot be split into quintiles because about 97% of customers have one order |
| **Segment** | ordered rule ladder: Champions → Loyal Repeat → At-Risk Repeat → Promising New → High-Value Lapsed → One-Time Purchasers → Inactive | person | Every customer gets exactly one segment (dbt test) |
| **Delivered order** | status `delivered` with a customer delivery timestamp | order | 8 "delivered" orders without a date are excluded from delivery metrics |
| **Late** | delivery *date* > estimated delivery *date* | order | Calendar-date comparison, since the estimate has no time component |
| **On-time rate** | 1 − late rate over delivered orders | order | |
| **Delivery days** | purchase timestamp → customer delivery timestamp, in days | order | Stage durations: approval, hand-off to carrier, carrier → customer |
| **Promised days** | purchase → estimated delivery date | order | |
| **Days late** | delivery date − estimated date, for late orders | order | |
| **Distance (km)** | haversine between seller and customer zip-prefix centroids | order (primary seller) | Straight-line proxy, not route distance |
| **Order review** | score of the latest-answered review linked to the order | `fact_reviews.is_order_primary_review` | `review_id` is not unique in the source (789 IDs cover several orders) |
| **Low review** | score 1 or 2 | order | |
| **Category share / Pareto** | category GMV / total; cumulative share sorted desc | item | The 80/20 split is measured, not assumed |
| **Seller attribution** | delivery and review metrics from **single-seller orders only** | `int_sellers__order_outcomes` | Avoids blaming every seller of a multi-seller order (1,278 such orders) |
| **Rankable seller** | ≥30 attributable delivered orders | `mart_seller_performance` | Small samples are labelled "Insufficient volume", not ranked |
| **Composite seller score** | 35% on-time + 35% review + 15% carrier hand-off + 15% non-cancellation (percent ranks × 100) | seller | Sensitivity to the weights is tested (`seller_weight_sensitivity.json`) |
| **Reliable month** | fully observed month with ≥10% of the median monthly order count | `mart_monthly_revenue.is_reliable` | MoM/YoY only when both months are reliable |
| **Jan–Aug YoY** | Jan–Aug 2018 vs Jan–Aug 2017 | month | Comparable calendar months only |
