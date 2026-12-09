{{ config(post_hook=["{{ primary_key('order_date') }}"]) }}
-- Grain: one row per calendar day between the first and last purchase in the data (days with no
-- orders are present with zeros). GMV = item price + freight of valid-sale orders.
with bounds as (
    select min(purchased_at)::date as first_day, max(purchased_at)::date as last_day from {{ ref('fact_orders') }}
),
days as (
    select d.* from {{ ref('dim_date') }} d cross join bounds b
    where d.calendar_date between b.first_day and b.last_day
),
daily as (
    select purchased_at::date as order_date,
           count(*)                                                 as orders_placed,
           count(*) filter (where is_valid_sale)                    as valid_orders,
           count(*) filter (where order_status = 'delivered')       as delivered_orders,
           count(*) filter (where is_canceled_or_unavailable)       as canceled_orders,
           coalesce(sum(order_gmv) filter (where is_valid_sale), 0)      as gmv,
           coalesce(sum(items_value) filter (where is_valid_sale), 0)    as item_sales_value,
           coalesce(sum(freight_value) filter (where is_valid_sale), 0)  as freight_value,
           coalesce(sum(payment_total) filter (where is_valid_sale), 0)  as payments_observed,
           count(distinct customer_unique_id) filter (where is_valid_sale) as unique_customers
    from {{ ref('fact_orders') }}
    group by 1
)

select
    d.calendar_date                                         as order_date,
    d.date_key,
    d.iso_day_of_week,
    d.day_name,
    d.is_weekend,
    d.is_national_holiday,
    d.is_commercial_event,
    d.event_names,
    d.is_in_analysis_window,
    coalesce(x.orders_placed, 0)     as orders_placed,
    coalesce(x.valid_orders, 0)      as valid_orders,
    coalesce(x.delivered_orders, 0)  as delivered_orders,
    coalesce(x.canceled_orders, 0)   as canceled_orders,
    coalesce(x.gmv, 0)               as gmv,
    coalesce(x.item_sales_value, 0)  as item_sales_value,
    coalesce(x.freight_value, 0)     as freight_value,
    coalesce(x.payments_observed, 0) as payments_observed,
    coalesce(x.unique_customers, 0)  as unique_customers,
    {{ safe_divide('coalesce(x.gmv, 0)', 'x.valid_orders') }}                                  as avg_order_value,
    sum(coalesce(x.gmv, 0)) over (order by d.calendar_date rows between 6 preceding and current row)   as gmv_rolling_7d,
    avg(coalesce(x.valid_orders, 0)) over (order by d.calendar_date rows between 6 preceding and current row) as orders_rolling_7d_avg,
    avg(coalesce(x.valid_orders, 0)) over (order by d.calendar_date rows between 27 preceding and current row) as orders_rolling_28d_avg,
    sum(coalesce(x.gmv, 0)) over (order by d.calendar_date rows between unbounded preceding and current row) as gmv_running_total
from days d
left join daily x on x.order_date = d.calendar_date
