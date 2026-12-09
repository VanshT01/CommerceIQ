{{ config(post_hook=["{{ primary_key(['cohort_month', 'period_number']) }}"]) }}
-- Grain: one row per (acquisition cohort month, months since first purchase) for cohorts inside the
-- analysis window. Right-censoring: rows exist ONLY for observable periods
-- (period_number <= months between cohort and the last complete month), so unobservable future
-- periods are absent (NULL in a pivot) rather than reported as zero retention.
-- "Active" means purchased in that month; not purchasing is not the same as having churned.
with window_end as (select date_trunc('month', cast('{{ var("analysis_end_date") }}' as date))::date as last_month),
orders as (
    select h.customer_unique_id, h.cohort_month, h.order_gmv, h.order_sequence,
           {{ months_between('h.cohort_month', "date_trunc('month', h.purchased_at)::date") }} as period_number
    from {{ ref('int_customers__order_history') }} h
    where h.cohort_month >= cast('{{ var("analysis_start_date") }}' as date)
      and h.purchased_at < cast('{{ var("analysis_end_date") }}' as date) + 1
),
cohorts as (
    select cohort_month, count(distinct customer_unique_id) as cohort_size,
           {{ months_between('cohort_month', '(select last_month from window_end)') }} as max_observable_period
    from orders group by cohort_month
),
grid as (
    select c.cohort_month, c.cohort_size, c.max_observable_period, gs.period_number
    from cohorts c cross join lateral generate_series(0, c.max_observable_period) as gs(period_number)
),
activity as (
    select cohort_month, period_number,
           count(distinct customer_unique_id) as active_customers,
           sum(order_gmv)                     as period_gmv,
           count(*)                           as period_orders
    from orders group by 1, 2
),
second_purchases as (
    select cohort_month, period_number, count(*) as new_repeaters
    from orders where order_sequence = 2 group by 1, 2
)

select
    g.cohort_month,
    g.period_number,
    (g.cohort_month + g.period_number * interval '1 month')::date                as activity_month,
    g.cohort_size,
    g.max_observable_period,
    coalesce(a.active_customers, 0)                                             as active_customers,
    coalesce(a.active_customers, 0)::numeric / g.cohort_size                    as retention_rate,
    coalesce(a.period_orders, 0)                                                as period_orders,
    coalesce(a.period_gmv, 0)                                                   as period_gmv,
    sum(coalesce(a.period_gmv, 0)) over w / g.cohort_size                       as cumulative_gmv_per_customer,
    (sum(coalesce(sp.new_repeaters, 0)) over w)::numeric / g.cohort_size          as cumulative_repeat_rate
from grid g
left join activity a using (cohort_month, period_number)
left join second_purchases sp using (cohort_month, period_number)
window w as (partition by g.cohort_month order by g.period_number rows between unbounded preceding and current row)
