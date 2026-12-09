{{ config(post_hook=["{{ primary_key('period_scope') }}"]) }}
-- Grain: one row per reporting scope:
--   analysis_window : complete months var(analysis_start_date)..var(analysis_end_date)
--   full_history    : every order in the dataset (incl. sparse 2016 and truncated late-2018 months)
--   last_complete_month / prior_month / same_month_prior_year : for period comparisons
{% set end_month = "date_trunc('month', cast('" ~ var('analysis_end_date') ~ "' as date))::date" %}
with scopes as (
    select 'analysis_window' as period_scope, cast('{{ var("analysis_start_date") }}' as date) as start_date,
           cast('{{ var("analysis_end_date") }}' as date) as end_date
    union all select 'full_history', date '2016-01-01', date '2018-12-31'
    union all select 'last_complete_month', {{ end_month }}, ({{ end_month }} + interval '1 month' - interval '1 day')::date
    union all select 'prior_month', ({{ end_month }} - interval '1 month')::date, ({{ end_month }} - interval '1 day')::date
    union all select 'same_month_prior_year', ({{ end_month }} - interval '12 month')::date,
                     ({{ end_month }} - interval '11 month' - interval '1 day')::date
),
o as (
    select s.period_scope, s.start_date, s.end_date, f.*
    from scopes s join {{ ref('fact_orders') }} f
      on f.purchased_at >= s.start_date and f.purchased_at < s.end_date + 1
),
cust as (
    select period_scope, customer_unique_id, count(*) as n
    from o where is_valid_sale group by 1, 2
)

select
    o.period_scope,
    min(o.start_date)                                                           as start_date,
    min(o.end_date)                                                             as end_date,
    coalesce(sum(o.order_gmv) filter (where o.is_valid_sale), 0)                as gmv,
    coalesce(sum(o.items_value) filter (where o.is_valid_sale), 0)              as item_sales_value,
    coalesce(sum(o.freight_value) filter (where o.is_valid_sale), 0)            as freight_value,
    coalesce(sum(o.payment_total) filter (where o.is_valid_sale), 0)            as payments_observed,
    count(*)                                                                    as orders_placed,
    count(*) filter (where o.is_valid_sale)                                     as valid_orders,
    count(*) filter (where o.order_status = 'delivered')                        as delivered_orders,
    count(*) filter (where o.is_canceled_or_unavailable)                        as canceled_orders,
    avg(o.is_canceled_or_unavailable::int)                                      as cancel_rate,
    count(distinct o.customer_unique_id) filter (where o.is_valid_sale)         as unique_customers,
    (sum(o.order_gmv) filter (where o.is_valid_sale)) / nullif(count(*) filter (where o.is_valid_sale), 0) as avg_order_value,
    (select avg((c.n > 1)::int) from cust c where c.period_scope = o.period_scope) as repeat_customer_rate,
    avg((o.delivery_status = 'on_time')::int) filter (where o.delivery_status in ('late', 'on_time')) as on_time_rate,
    avg(o.delivery_days) filter (where o.delivery_status in ('late', 'on_time')) as avg_delivery_days,
    avg(o.review_score) filter (where o.is_valid_sale)                          as avg_review_score,
    avg((o.review_score <= 2)::int) filter (where o.is_valid_sale and o.review_score is not null) as low_review_share
from o
group by o.period_scope
