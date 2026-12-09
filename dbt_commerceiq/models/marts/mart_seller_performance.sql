{{ config(post_hook=["{{ primary_key('seller_id') }}"]) }}
-- Grain: one row per seller with at least one order in the analysis window.
-- Attribution: sales are exact (seller's own items). Service metrics (on-time, delivery time,
-- review, hand-off) use SINGLE-SELLER orders only. Sellers are ranked only when they have at least
-- var('min_seller_orders') attributable delivered orders (is_rankable).
-- Composite score (0-100) = weighted percentile ranks among rankable sellers:
--   on-time delivery 35%, average review 35%, on-time carrier hand-off 15%, non-cancellation 15%.
-- Weight sensitivity is analysed in analytics/sellers.py.
with so as (
    select * from {{ ref('int_sellers__order_outcomes') }}
    where purchased_at >= cast('{{ var("analysis_start_date") }}' as date)
      and purchased_at < cast('{{ var("analysis_end_date") }}' as date) + 1
),
agg as (
    select
        seller_id,
        count(*)                                                          as orders_all_statuses,
        count(*) filter (where is_valid_sale)                             as orders,
        count(*) filter (where is_canceled_or_unavailable)                as canceled_orders,
        sum(items) filter (where is_valid_sale)                           as items_sold,
        coalesce(sum(seller_gmv) filter (where is_valid_sale), 0)         as gmv,
        coalesce(sum(items_value) filter (where is_valid_sale), 0)        as item_sales_value,
        count(distinct customer_unique_id) filter (where is_valid_sale)   as customers,
        count(distinct customer_state) filter (where is_valid_sale)       as states_served,
        count(*) filter (where is_single_seller_order and delivery_status in ('late', 'on_time')) as attributable_delivered_orders,
        avg(case when delivery_status = 'on_time' then 1.0 when delivery_status = 'late' then 0.0 end)
            filter (where is_single_seller_order)                         as on_time_rate,
        avg(delivery_days) filter (where is_single_seller_order and delivery_status in ('late', 'on_time')) as avg_delivery_days,
        avg(greatest(days_vs_estimate, 0)) filter (where is_single_seller_order and delivery_status = 'late') as avg_days_late_when_late,
        avg(review_score) filter (where is_single_seller_order)          as avg_review_score,
        count(review_score) filter (where is_single_seller_order)        as attributable_reviews,
        avg(case when is_late_handoff then 1.0 when not is_late_handoff then 0.0 end)
            filter (where is_single_seller_order)                         as late_handoff_rate,
        min(purchased_at)                                                 as first_order_at,
        max(purchased_at)                                                 as last_order_at
    from so group by seller_id
),
with_flags as (
    select a.*,
           {{ safe_divide('a.canceled_orders', 'a.orders_all_statuses') }} as cancel_rate,
           a.attributable_delivered_orders >= {{ var('min_seller_orders') }}  as is_rankable
    from agg a
),
scored as (
    select w.*,
        case when is_rankable then percent_rank() over (partition by is_rankable order by on_time_rate) end           as pr_on_time,
        case when is_rankable then percent_rank() over (partition by is_rankable order by avg_review_score) end       as pr_review,
        case when is_rankable then percent_rank() over (partition by is_rankable order by late_handoff_rate desc) end as pr_handoff,
        case when is_rankable then percent_rank() over (partition by is_rankable order by cancel_rate desc) end       as pr_cancel
    from with_flags w
),
final0 as (
    select s.*,
        round((100 * (0.35 * pr_on_time + 0.35 * pr_review + 0.15 * coalesce(pr_handoff, 0.5) + 0.15 * pr_cancel))::numeric, 1)
            as composite_score
    from scored s
),
final as (
    select f0.*,
        case when is_rankable then percent_rank() over (partition by is_rankable order by composite_score) end as score_pct
    from final0 f0
)

select
    f.seller_id,
    d.seller_state,
    d.seller_region,
    f.orders, f.orders_all_statuses, f.canceled_orders, f.cancel_rate,
    f.items_sold, f.gmv, f.item_sales_value,
    f.gmv / sum(f.gmv) over ()                         as gmv_share,
    f.customers, f.states_served,
    f.attributable_delivered_orders, f.on_time_rate, 1 - f.on_time_rate as late_rate,
    f.avg_delivery_days, f.avg_days_late_when_late,
    f.attributable_reviews, f.avg_review_score,
    f.late_handoff_rate,
    f.is_rankable,
    f.composite_score,
    case when f.is_rankable then dense_rank() over (partition by f.is_rankable order by f.composite_score desc) end as composite_rank,
    case when not f.is_rankable then 'Insufficient volume'
         when f.score_pct < 0.10 then 'Bottom 10%'
         when f.score_pct < 0.50 then 'Below median'
         when f.score_pct < 0.90 then 'Above median'
         else 'Top 10%' end as performance_tier,
    f.first_order_at, f.last_order_at
from final f
left join {{ ref('dim_sellers') }} d using (seller_id)
