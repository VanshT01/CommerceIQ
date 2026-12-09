-- Fan-out regression test: order-level GMV in fact_orders must equal the sum of its items.
-- If items were joined to payments or reviews before aggregation, this would fail.
with items as (select order_id, sum(item_gmv) as gmv from {{ ref('fact_order_items') }} group by order_id)
select f.order_id, f.order_gmv, i.gmv
from {{ ref('fact_orders') }} f
left join items i using (order_id)
where abs(f.order_gmv - coalesce(i.gmv, 0)) > 0.01
