-- Grain: one row per order that has payments.
with ranked as (
    select *, row_number() over (partition by order_id order by payment_value desc, payment_sequential) as rn
    from {{ ref('stg_olist__payments') }}
)

select
    order_id,
    count(*)                                              as payment_count,
    sum(payment_value)                                    as payment_total,
    max(case when rn = 1 then payment_type end)           as primary_payment_type,
    max(payment_installments)                             as max_installments,
    bool_or(payment_type = 'voucher')                     as used_voucher,
    count(distinct payment_type)                          as distinct_payment_types
from ranked
group by order_id
