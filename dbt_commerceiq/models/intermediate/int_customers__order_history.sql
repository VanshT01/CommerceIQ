{{ config(materialized="table") }}
-- Grain: one row per valid (non-canceled) order, sequenced within each PERSON (customer_unique_id).
-- customer_id is order-scoped in Olist, so longitudinal behaviour must use customer_unique_id.
select
    customer_unique_id,
    order_id,
    purchased_at,
    order_gmv,
    payment_total,
    customer_state,
    row_number() over (partition by customer_unique_id order by purchased_at, order_id)  as order_sequence,
    lag(purchased_at) over (partition by customer_unique_id order by purchased_at, order_id) as previous_purchased_at,
    {{ days_between('lag(purchased_at) over (partition by customer_unique_id order by purchased_at, order_id)', 'purchased_at') }}
                                                                                          as days_since_previous_order,
    lead(purchased_at) over (partition by customer_unique_id order by purchased_at, order_id) as next_purchased_at,
    date_trunc('month', min(purchased_at) over (partition by customer_unique_id))::date   as cohort_month
from {{ ref('int_orders__enriched') }}
where is_valid_sale
