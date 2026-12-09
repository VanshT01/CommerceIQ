{{ config(post_hook=["{{ primary_key(['month', 'payment_type']) }}"]) }}
-- Grain: one row per (purchase month, payment type) for valid-sale orders. Built from fact_payments
-- (payment-sequence grain); order counts use DISTINCT order_id so split payments are not double counted.
with p as (
    select fp.*, d.month_start as month
    from {{ ref('fact_payments') }} fp
    join {{ ref('dim_date') }} d on d.date_key = fp.purchase_date_key
    where fp.is_valid_sale
)

select
    month,
    payment_type,
    count(*)                                                     as payment_records,
    count(distinct order_id)                                     as orders_using_method,
    sum(payment_value)                                           as payment_value,
    avg(payment_value)                                           as avg_payment_value,
    avg(payment_installments) filter (where payment_type = 'credit_card') as avg_credit_installments,
    sum(payment_value) / sum(sum(payment_value)) over (partition by month) as share_of_month_value
from p
group by month, payment_type
