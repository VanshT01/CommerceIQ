{{ config(indexes=[{'columns': ["payment_type"]}], post_hook=[
    "{{ primary_key(['order_id', 'payment_sequential']) }}",
    "{{ foreign_key('order_id', ref('fact_orders'), 'order_id') }}",
    "{{ foreign_key('purchase_date_key', ref('dim_date'), 'date_key') }}",
    "{{ check_constraint('non_negative', 'payment_value >= 0 and payment_installments >= 0') }}"
]) }}
-- depends_on: {{ ref('dim_date') }}
-- depends_on: {{ ref('fact_orders') }}
-- Grain: one row per payment sequence within an order (order_id, payment_sequential).
select
    p.order_id,
    p.payment_sequential,
    {{ date_key('o.purchased_at') }}  as purchase_date_key,
    o.is_valid_sale,
    p.payment_type,
    p.payment_installments,
    p.payment_value
from {{ ref('stg_olist__payments') }} p
inner join {{ ref('stg_olist__orders') }} o using (order_id)
