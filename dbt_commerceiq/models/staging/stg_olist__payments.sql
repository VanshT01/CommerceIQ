-- Grain: one row per payment sequence within an order (order_id, payment_sequential).
select
    p.order_id,
    p.payment_sequential::int                                       as payment_sequential,
    case when p.payment_type = 'not_defined' then 'unknown' else lower(p.payment_type) end as payment_type,
    p.payment_installments::int                                     as payment_installments,
    round(p.payment_value::numeric, 2)                              as payment_value
from {{ source('olist', 'order_payments') }} p
inner join {{ ref('stg_olist__orders') }} o using (order_id)
