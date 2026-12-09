-- Grain: one row per (product category, purchase month) for valid-sale orders.
-- Item metrics are at item grain (additive). Order outcome metrics (late, review) count each
-- order once per category it contains; they are therefore NOT additive across categories.
with items as (
    select i.order_id, i.price, i.freight_value, p.category_name, p.category_label
    from {{ ref('stg_olist__order_items') }} i
    inner join {{ ref('stg_olist__products') }} p using (product_id)
),
order_category as (
    select distinct i.order_id, i.category_name from items i
)

select
    i.category_name,
    max(i.category_label)                                   as category_label,
    date_trunc('month', o.purchased_at)::date               as month,
    count(*)                                                as items_sold,
    count(distinct i.order_id)                              as orders,
    count(distinct o.customer_unique_id)                    as customers,
    sum(i.price)                                            as items_value,
    sum(i.freight_value)                                    as freight_value,
    sum(i.price + i.freight_value)                          as gmv,
    avg(i.price)                                            as avg_item_price
from items i
inner join {{ ref('int_orders__enriched') }} o using (order_id)
where o.is_valid_sale
group by i.category_name, date_trunc('month', o.purchased_at)::date
