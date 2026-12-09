-- Grain: one row per order. Standardises names/status and adds data-quality flags.
with source as (
    select * from {{ source('olist', 'orders') }}
    where {{ batch_filter('order_purchase_timestamp') }}
)

select
    order_id,
    customer_id,
    lower(trim(order_status))                         as order_status,
    order_purchase_timestamp                          as purchased_at,
    order_approved_at                                 as approved_at,
    order_delivered_carrier_date                      as shipped_to_carrier_at,
    order_delivered_customer_date                     as delivered_at,
    cast(order_estimated_delivery_date as date)       as estimated_delivery_date,
    lower(trim(order_status)) in {{ valid_sale_statuses() }}            as is_valid_sale,
    lower(trim(order_status)) in ('canceled', 'unavailable')            as is_canceled_or_unavailable,
    -- Source anomalies (kept, flagged; durations that become negative are nulled downstream)
    coalesce(order_delivered_carrier_date < order_purchase_timestamp, false)       as dq_carrier_before_purchase,
    coalesce(order_delivered_customer_date < order_delivered_carrier_date, false)  as dq_delivered_before_carrier,
    (lower(trim(order_status)) = 'delivered' and order_delivered_customer_date is null) as dq_delivered_without_date
from source
