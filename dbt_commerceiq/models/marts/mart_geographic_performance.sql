{{ config(post_hook=["{{ primary_key('state_code') }}"]) }}
-- Grain: one row per Brazilian state (27). Demand-side metrics by CUSTOMER state; supply-side
-- metrics (sellers, seller GMV) by SELLER state. State level is the most granular geography
-- exposed in dashboards and exports (privacy-safe aggregation).
with orders as (
    select * from {{ ref('fact_orders') }}
    where is_valid_sale
      and purchased_at >= cast('{{ var("analysis_start_date") }}' as date)
      and purchased_at < cast('{{ var("analysis_end_date") }}' as date) + 1
),
demand as (
    select customer_state as state_code,
           count(distinct customer_unique_id)                        as customers,
           count(*)                                                  as orders,
           sum(order_gmv)                                            as gmv,
           sum(items_value)                                          as item_sales_value,
           sum(freight_value)                                        as freight_value,
           avg(order_gmv)                                            as avg_order_value,
           avg(freight_value)                                        as avg_freight_per_order,
           sum(freight_value) / nullif(sum(items_value), 0)          as freight_to_item_ratio,
           avg(is_late::int) filter (where delivery_status in ('late', 'on_time')) as late_rate,
           avg(delivery_days) filter (where delivery_status in ('late', 'on_time')) as avg_delivery_days,
           avg(review_score)                                         as avg_review_score,
           avg(seller_customer_distance_km)                          as avg_distance_km,
           avg((primary_seller_state = customer_state)::int)         as same_state_seller_share
    from orders group by customer_state
),
supply as (
    select i.seller_state as state_code, count(distinct i.seller_id) as active_sellers, sum(i.item_gmv) as seller_gmv
    from {{ ref('fact_order_items') }} i
    join orders o using (order_id)
    group by i.seller_state
)

select
    s.state_code, s.state_name, s.region,
    coalesce(d.customers, 0) as customers,
    coalesce(d.orders, 0)    as orders,
    coalesce(d.gmv, 0)       as gmv,
    coalesce(d.gmv, 0) / sum(coalesce(d.gmv, 0)) over () as gmv_share,
    d.item_sales_value, d.freight_value, d.avg_order_value, d.avg_freight_per_order, d.freight_to_item_ratio,
    d.late_rate, d.avg_delivery_days, d.avg_review_score, d.avg_distance_km, d.same_state_seller_share,
    coalesce(sp.active_sellers, 0) as active_sellers,
    coalesce(sp.seller_gmv, 0)     as seller_gmv
from {{ ref('brazil_states') }} s
left join demand d using (state_code)
left join supply sp using (state_code)
