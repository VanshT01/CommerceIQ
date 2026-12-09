{{ config(indexes=[{"columns": ["segment"]}], post_hook=["{{ primary_key('customer_unique_id') }}"]) }}
-- Grain: one row per customer in mart_customer_overview.
-- Scoring (documented in docs/metric_definitions.md):
--  * R and M: quintile scores 1-5 from percent_rank, so TIED values always receive the same score
--    (unlike ntile, which splits ties arbitrarily). R: more recent = higher.
--  * F: ~97% of customers have exactly one observed order, so frequency quintiles are meaningless.
--    F is a business tier instead: 1 = one order, 2 = two orders, 3 = three or more.
--  * Segments are a complete, mutually exclusive rule ladder evaluated top to bottom.
with base as (
    select customer_unique_id, customer_state, customer_region, cohort_month,
           recency_days, observed_orders as frequency, observed_gmv as monetary, avg_order_value
    from {{ ref('mart_customer_overview') }}
),
scored as (
    select *,
        least(5, 1 + floor(percent_rank() over (order by recency_days desc) * 5))::int as r_score,
        least(5, 1 + floor(percent_rank() over (order by monetary) * 5))::int          as m_score,
        case when frequency = 1 then 1 when frequency = 2 then 2 else 3 end           as f_score
    from base
)

select
    *,
    'R' || r_score || '-F' || f_score || '-M' || m_score as rfm_cell,
    case
        when f_score >= 2 and r_score >= 3 and m_score >= 4 then 'Champions'
        when f_score >= 2 and r_score >= 3                  then 'Loyal Repeat'
        when f_score >= 2                                   then 'At-Risk Repeat'
        when r_score >= 4                                   then 'Promising New'
        when m_score >= 4                                   then 'High-Value Lapsed'
        when r_score = 3                                    then 'One-Time Purchasers'
        else 'Inactive'
    end as segment
from scored
