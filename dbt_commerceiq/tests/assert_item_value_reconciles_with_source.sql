-- Revenue reconciliation: item price and freight in the warehouse must equal the raw source totals
-- (to the cent). Catches dropped rows and join fan-out in fact_order_items.
{% if not var('batch_end_date', none) %}
with src as (select round(sum(price)::numeric, 2) as price, round(sum(freight_value)::numeric, 2) as freight from {{ source('olist', 'order_items') }}),
     wh  as (select round(sum(price), 2) as price, round(sum(freight_value), 2) as freight from {{ ref('fact_order_items') }})
select * from src, wh where abs(src.price - wh.price) > 0.01 or abs(src.freight - wh.freight) > 0.01
{% else %}
select 1 where false
{% endif %}
