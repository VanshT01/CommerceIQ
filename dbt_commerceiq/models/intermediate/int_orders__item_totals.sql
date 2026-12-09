-- Grain: one row per order that has items. Aggregates items BEFORE joining to orders so that
-- item-level values are never multiplied by payment or review rows (join fan-out prevention).
with items as (
    select i.*, p.category_name,
           row_number() over (partition by i.order_id order by i.price desc, i.order_item_id) as value_rank
    from {{ ref('stg_olist__order_items') }} i
    left join {{ ref('stg_olist__products') }} p using (product_id)
)

select
    order_id,
    count(*)                                         as item_count,
    count(distinct product_id)                       as distinct_products,
    count(distinct seller_id)                        as distinct_sellers,
    count(distinct category_name)                    as distinct_categories,
    sum(price)                                       as items_value,
    sum(freight_value)                               as freight_value,
    sum(price) + sum(freight_value)                  as order_gmv,
    max(shipping_limit_at)                           as max_shipping_limit_at,
    max(case when value_rank = 1 then seller_id end)     as primary_seller_id,
    max(case when value_rank = 1 then product_id end)    as primary_product_id,
    max(case when value_rank = 1 then category_name end) as primary_category
from items
group by order_id
