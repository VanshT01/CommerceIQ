-- Payment aggregation: fact_orders.payment_total summed over orders equals fact_payments total,
-- and both equal the raw source (no fan-out from multiple payment sequences).
{% if not var('batch_end_date', none) %}
with a as (select round(sum(payment_total), 2) as v from {{ ref('fact_orders') }}),
     b as (select round(sum(payment_value), 2) as v from {{ ref('fact_payments') }}),
     c as (select round(sum(payment_value)::numeric, 2) as v from {{ source('olist', 'order_payments') }})
select a.v as fact_orders_total, b.v as fact_payments_total, c.v as source_total
from a, b, c where abs(a.v - b.v) > 0.01 or abs(b.v - c.v) > 0.01
{% else %}
select 1 where false
{% endif %}
