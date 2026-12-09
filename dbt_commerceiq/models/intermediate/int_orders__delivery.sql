-- Grain: one row per order. Fulfilment stage durations (days) and lateness.
-- Negative stage durations caused by source timestamp anomalies are set to NULL rather than
-- silently treated as valid; lateness compares calendar dates (delivered date vs promised date).
with o as (select * from {{ ref('stg_olist__orders') }})

select
    order_id,
    {{ days_between('purchased_at', 'approved_at') }} * 24                      as hours_to_approval,
    case when not dq_carrier_before_purchase and shipped_to_carrier_at >= approved_at
         then {{ days_between('approved_at', 'shipped_to_carrier_at') }} end    as days_approval_to_carrier,
    case when not dq_delivered_before_carrier
         then {{ days_between('shipped_to_carrier_at', 'delivered_at') }} end   as days_carrier_to_customer,
    {{ days_between('purchased_at', 'delivered_at') }}                          as delivery_days,
    (estimated_delivery_date - cast(purchased_at as date))                      as promised_days,
    case when delivered_at is not null
         then (cast(delivered_at as date) - estimated_delivery_date) end        as days_vs_estimate,
    case
        when order_status = 'delivered' and delivered_at is not null
            then case when cast(delivered_at as date) > estimated_delivery_date then 'late' else 'on_time' end
        when is_canceled_or_unavailable then 'canceled'
        else 'not_delivered'
    end                                                                         as delivery_status
from o
