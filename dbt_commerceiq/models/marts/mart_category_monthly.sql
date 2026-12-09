{{ config(post_hook=["{{ primary_key(['category_name', 'month']) }}"]) }}
-- Grain: one row per (category, month) for all months with sales. Used for category trends and
-- seasonality. Includes the monthly reliability flag from mart_monthly_revenue.
select
    c.category_name,
    c.category_label,
    c.month,
    c.items_sold,
    c.orders,
    c.customers,
    c.items_value,
    c.freight_value,
    c.gmv,
    c.avg_item_price,
    c.gmv / nullif(m.gmv, 0) as share_of_month_gmv,
    m.is_reliable            as is_reliable_month
from {{ ref('int_category__monthly_performance') }} c
join {{ ref('mart_monthly_revenue') }} m using (month)
