{{ config(post_hook=["{{ primary_key(['purchase_month', 'customer_state']) }}"]) }}
-- Grain: one row per (purchase month, customer state) for DELIVERED orders (late or on_time) in
-- the analysis window. Late = delivered calendar date after the promised (estimated) date.
-- Distance is the straight-line distance between zip-prefix centroids, NOT route distance.
select
    f.purchase_month,
    f.customer_state,
    max(s.region)                                                            as customer_region,
    count(*)                                                                 as delivered_orders,
    count(*) filter (where f.is_late)                                        as late_orders,
    avg(f.is_late::int)                                                      as late_rate,
    avg(f.delivery_days)                                                     as avg_delivery_days,
    percentile_cont(0.5) within group (order by f.delivery_days)             as median_delivery_days,
    percentile_cont(0.9) within group (order by f.delivery_days)             as p90_delivery_days,
    avg(f.promised_days)                                                     as avg_promised_days,
    avg(f.days_late) filter (where f.is_late)                                as avg_days_late_when_late,
    avg(f.hours_to_approval)                                                 as avg_hours_to_approval,
    avg(f.days_approval_to_carrier)                                          as avg_days_approval_to_carrier,
    avg(f.days_carrier_to_customer)                                          as avg_days_carrier_to_customer,
    avg(f.freight_value)                                                     as avg_freight_value,
    avg(f.seller_customer_distance_km)                                       as avg_distance_km,
    avg(f.review_score) filter (where not f.is_late)                         as avg_review_on_time,
    avg(f.review_score) filter (where f.is_late)                             as avg_review_late
from {{ ref('fact_orders') }} f
left join {{ ref('brazil_states') }} s on s.state_code = f.customer_state
where f.delivery_status in ('late', 'on_time')
  and f.purchased_at >= cast('{{ var("analysis_start_date") }}' as date)
  and f.purchased_at < cast('{{ var("analysis_end_date") }}' as date) + 1
group by f.purchase_month, f.customer_state
