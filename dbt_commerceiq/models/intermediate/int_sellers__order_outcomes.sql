{{ config(materialized="table") }}
-- Grain: one row per (seller_id, order_id).
-- Attribution rules (docs/metric_definitions.md):
--  * Merchandise value / items are attributed exactly (from the seller's own items).
--  * Delivery outcome and review score are ORDER-level. They are attributed to a seller only when
--    the order contains a single seller (is_single_seller_order); multi-seller orders are excluded
--    from seller service metrics because the outcome cannot be assigned to one seller.
--  * Carrier hand-off punctuality is seller-controllable: carrier date vs the seller's own
--    shipping_limit_date (still order-level carrier timestamp, so also single-seller only).
with seller_items as (
    select order_id, seller_id,
           count(*)               as items,
           sum(price)             as items_value,
           sum(freight_value)     as freight_value,
           max(shipping_limit_at) as shipping_limit_at
    from {{ ref('stg_olist__order_items') }}
    group by order_id, seller_id
)

select
    si.seller_id,
    si.order_id,
    o.customer_unique_id,
    o.customer_state,
    o.purchased_at,
    o.order_status,
    o.is_valid_sale,
    o.is_canceled_or_unavailable,
    si.items,
    si.items_value,
    si.freight_value,
    si.items_value + si.freight_value                           as seller_gmv,
    o.distinct_sellers = 1                                      as is_single_seller_order,
    o.delivery_status,
    o.delivery_days,
    o.days_vs_estimate,
    o.review_score,
    case when o.shipped_to_carrier_at is not null and not o.dq_carrier_before_purchase
         then o.shipped_to_carrier_at > si.shipping_limit_at end as is_late_handoff
from seller_items si
inner join {{ ref('int_orders__enriched') }} o using (order_id)
