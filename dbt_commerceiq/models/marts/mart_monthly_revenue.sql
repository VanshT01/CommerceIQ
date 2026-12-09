{{ config(post_hook=["{{ primary_key('month') }}"]) }}
-- Grain: one row per calendar month between the first and last purchase month.
-- Period-over-period growth is only computed when BOTH periods are reliable (fully observed and
-- not sparse); otherwise it is NULL and comparison_note explains why.
with coverage as (
    select min(purchased_at) as first_ts, max(purchased_at) as last_ts from {{ ref('fact_orders') }}
),
months as (
    select distinct d.month_start as month
    from {{ ref('dim_date') }} d cross join coverage c
    where d.calendar_date between c.first_ts::date and c.last_ts::date
),
agg as (
    select purchase_month as month,
           count(*)                                                     as orders_placed,
           count(*) filter (where is_valid_sale)                        as valid_orders,
           count(*) filter (where order_status = 'delivered')           as delivered_orders,
           count(*) filter (where is_canceled_or_unavailable)           as canceled_orders,
           coalesce(sum(order_gmv) filter (where is_valid_sale), 0)     as gmv,
           coalesce(sum(items_value) filter (where is_valid_sale), 0)   as item_sales_value,
           coalesce(sum(freight_value) filter (where is_valid_sale), 0) as freight_value,
           coalesce(sum(payment_total) filter (where is_valid_sale), 0) as payments_observed,
           count(distinct customer_unique_id) filter (where is_valid_sale) as active_customers
    from {{ ref('fact_orders') }}
    group by 1
),
new_cust as (
    select cohort_month as month, count(*) as new_customers
    from {{ ref('int_customers__order_history') }} where order_sequence = 1 group by 1
),
base as (
    select m.month,
           coalesce(a.orders_placed, 0) as orders_placed, coalesce(a.valid_orders, 0) as valid_orders,
           coalesce(a.delivered_orders, 0) as delivered_orders, coalesce(a.canceled_orders, 0) as canceled_orders,
           coalesce(a.gmv, 0) as gmv, coalesce(a.item_sales_value, 0) as item_sales_value,
           coalesce(a.freight_value, 0) as freight_value, coalesce(a.payments_observed, 0) as payments_observed,
           coalesce(a.active_customers, 0) as active_customers, coalesce(n.new_customers, 0) as new_customers,
           (m.month >= c.first_ts::date
                and (m.month + interval '1 month' - interval '1 day')::date <= c.last_ts::date) as is_fully_observed
    from months m
    cross join coverage c
    left join agg a using (month)
    left join new_cust n using (month)
),
-- Median monthly orders is computed separately (percentile_cont is not a window function in PostgreSQL).
median as (select percentile_cont(0.5) within group (order by valid_orders) as median_orders from base),
flagged as (
    select b.*, (b.valid_orders < 0.10 * md.median_orders) as is_sparse,
           b.is_fully_observed and not (b.valid_orders < 0.10 * md.median_orders) as is_reliable
    from base b cross join median md
),
w as (
    select f.*,
        lag(gmv) over (order by month)          as prev_month_gmv,
        lag(is_reliable) over (order by month)  as prev_month_reliable,
        lag(gmv, 12) over (order by month)      as prev_year_gmv,
        lag(is_reliable, 12) over (order by month) as prev_year_reliable,
        lag(valid_orders) over (order by month) as prev_month_orders
    from flagged f
)

select
    month,
    orders_placed, valid_orders, delivered_orders, canceled_orders,
    gmv, item_sales_value, freight_value, payments_observed,
    active_customers, new_customers, active_customers - new_customers as returning_customers,
    {{ safe_divide('gmv', 'valid_orders') }}                         as avg_order_value,
    {{ safe_divide('canceled_orders', 'orders_placed') }}            as cancel_rate,
    is_fully_observed, is_sparse, is_reliable,
    case when is_reliable and prev_month_reliable then {{ safe_divide('gmv - prev_month_gmv', 'prev_month_gmv') }} end as gmv_mom_growth,
    case when is_reliable and prev_month_reliable then {{ safe_divide('valid_orders - prev_month_orders', 'prev_month_orders') }} end as orders_mom_growth,
    case when is_reliable and prev_year_reliable then {{ safe_divide('gmv - prev_year_gmv', 'prev_year_gmv') }} end as gmv_yoy_growth,
    avg(case when is_reliable then gmv end) over (order by month rows between 2 preceding and current row) as gmv_rolling_3m_avg,
    sum(gmv) over (order by month rows between unbounded preceding and current row)                         as gmv_running_total,
    case
        when not is_fully_observed then 'Partial month: data coverage does not span the full month'
        when is_sparse then 'Sparse month: <10% of median monthly orders (platform onboarding or data cut-off)'
        when not coalesce(prev_month_reliable, false) then 'No reliable prior month for MoM comparison'
        else null
    end as comparison_note
from w
