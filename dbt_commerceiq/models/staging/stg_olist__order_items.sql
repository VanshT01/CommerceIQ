-- Grain: one row per order item (order_id, order_item_id).
select
    i.order_id,
    i.order_item_id::int                as order_item_id,
    i.product_id,
    i.seller_id,
    i.shipping_limit_date              as shipping_limit_at,
    round(i.price::numeric, 2)         as price,
    round(i.freight_value::numeric, 2) as freight_value
from {{ source('olist', 'order_items') }} i
inner join {{ ref('stg_olist__orders') }} o using (order_id)   -- respects batch simulation
