{{ config(post_hook=["{{ primary_key('category_name') }}"]) }}
-- Grain: one row per product category, over the analysis window.
-- Merchandise metrics use ORDER-ITEM grain (exact, additive). Order outcomes (late delivery, review)
-- are measured on the distinct orders containing the category: an order with two categories counts
-- in both, so outcome columns are not additive across categories.
-- Growth compares the comparable periods Jan-Aug 2018 vs Jan-Aug 2017.
with items as (
    select fi.*, o.customer_unique_id, o.delivery_status, o.delivery_days, o.review_score,
           o.purchased_at::date as order_date
    from {{ ref('fact_order_items') }} fi
    join {{ ref('fact_orders') }} o using (order_id)
    where fi.is_valid_sale
      and o.purchased_at >= cast('{{ var("analysis_start_date") }}' as date)
      and o.purchased_at < cast('{{ var("analysis_end_date") }}' as date) + 1
),
order_cat as (
    select distinct category_name, order_id, delivery_status, delivery_days, review_score from items
),
outcomes as (
    select category_name,
           count(*) filter (where delivery_status in ('late', 'on_time'))                        as delivered_orders,
           avg(case when delivery_status = 'late' then 1.0 when delivery_status = 'on_time' then 0.0 end) as late_rate,
           avg(delivery_days) filter (where delivery_status in ('late', 'on_time'))             as avg_delivery_days,
           avg(review_score)                                                                     as avg_review_score,
           count(review_score)                                                                   as reviewed_orders,
           avg(case when review_score <= 2 then 1.0 when review_score is not null then 0.0 end)  as low_review_share
    from order_cat group by category_name
),
sales as (
    select category_name,
           count(*)                              as items_sold,
           count(distinct order_id)              as orders,
           count(distinct customer_unique_id)    as customers,
           count(distinct product_id)            as products_sold,
           count(distinct seller_id)             as sellers,
           sum(price)                            as item_sales_value,
           sum(freight_value)                    as freight_value,
           sum(item_gmv)                         as gmv,
           avg(price)                            as avg_item_price,
           percentile_cont(0.5) within group (order by price) as median_item_price,
           sum(item_gmv) filter (where order_date between '2017-01-01' and '2017-08-31') as gmv_jan_aug_2017,
           sum(item_gmv) filter (where order_date between '2018-01-01' and '2018-08-31') as gmv_jan_aug_2018
    from items group by category_name
),
ranked as (
    select s.*,
           s.gmv / sum(s.gmv) over ()                                                       as gmv_share,
           dense_rank() over (order by s.gmv desc)                                          as gmv_rank,
           sum(s.gmv) over (order by s.gmv desc, s.category_name rows between unbounded preceding and current row)
               / sum(s.gmv) over ()                                                         as cumulative_gmv_share,
           row_number() over (order by s.gmv desc, s.category_name)                         as pareto_position,
           count(*) over ()                                                                 as total_categories
    from sales s
)

select
    r.category_name,
    initcap(replace(r.category_name, '_', ' '))      as category_label,
    r.gmv_rank, r.pareto_position, r.total_categories,
    r.items_sold, r.orders, r.customers, r.products_sold, r.sellers,
    r.item_sales_value, r.freight_value, r.gmv, r.gmv_share, r.cumulative_gmv_share,
    r.avg_item_price, r.median_item_price,
    r.gmv_jan_aug_2017, r.gmv_jan_aug_2018,
    case when r.gmv_jan_aug_2017 >= 10000
         then (r.gmv_jan_aug_2018 - r.gmv_jan_aug_2017) / r.gmv_jan_aug_2017 end as gmv_growth_jan_aug_yoy,
    o.delivered_orders, o.late_rate, o.avg_delivery_days,
    o.reviewed_orders, o.avg_review_score, o.low_review_share
from ranked r
left join outcomes o using (category_name)
