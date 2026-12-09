{{ config(indexes=[{"columns": ["cohort_month"]}], post_hook=["{{ primary_key('customer_unique_id') }}"]) }}
-- Grain: one row per person (customer_unique_id) with at least one valid order purchased on or
-- before var('analysis_end_date'). All spending is OBSERVED historical GMV, not predicted CLV.
-- observation_days = days between first purchase and the reference date (time at risk of repeating).
with hist as (
    select h.* from {{ ref('int_customers__order_history') }} h
    where h.purchased_at < cast('{{ var("analysis_end_date") }}' as date) + 1
),
first_orders as (
    select f.customer_unique_id, f.order_gmv as first_order_gmv, f.review_score as first_order_review_score,
           f.delivery_status as first_order_delivery_status, f.delivery_days as first_order_delivery_days,
           f.primary_category as first_order_category, f.primary_payment_type as first_order_payment_type,
           f.item_count as first_order_items, f.customer_state
    from hist h join {{ ref('fact_orders') }} f using (order_id)
    where h.order_sequence = 1
),
agg as (
    select customer_unique_id,
           min(purchased_at)                    as first_purchase_at,
           max(purchased_at)                    as last_purchase_at,
           min(cohort_month)                    as cohort_month,
           count(*)                             as observed_orders,
           sum(order_gmv)                       as observed_gmv,
           sum(payment_total)                   as observed_payments,
           avg(days_since_previous_order)       as avg_days_between_orders,
           min(days_since_previous_order)       as min_days_between_orders,
           max(case when order_sequence = 2 then purchased_at end) as second_purchase_at
    from hist group by customer_unique_id
)

select
    a.customer_unique_id,
    fo.customer_state,
    s.region                                                        as customer_region,
    a.cohort_month,
    a.first_purchase_at,
    a.last_purchase_at,
    a.second_purchase_at,
    a.observed_orders,
    a.observed_orders > 1                                           as is_repeat_customer,
    a.observed_gmv,
    a.observed_payments,
    a.observed_gmv / a.observed_orders                              as avg_order_value,
    a.avg_days_between_orders,
    a.min_days_between_orders,
    {{ days_between('a.first_purchase_at', 'a.second_purchase_at') }} as days_to_second_purchase,
    (cast('{{ var("rfm_reference_date") }}' as date) - a.last_purchase_at::date)  as recency_days,
    (cast('{{ var("rfm_reference_date") }}' as date) - a.first_purchase_at::date) as observation_days,
    (a.last_purchase_at::date - a.first_purchase_at::date)                        as active_span_days,
    fo.first_order_gmv,
    fo.first_order_items,
    fo.first_order_review_score,
    fo.first_order_delivery_status,
    fo.first_order_delivery_days,
    fo.first_order_category,
    fo.first_order_payment_type
from agg a
join first_orders fo using (customer_unique_id)
left join {{ ref('brazil_states') }} s on s.state_code = fo.customer_state
