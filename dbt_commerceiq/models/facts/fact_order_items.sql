{{ config(
    materialized='incremental',
    unique_key=['order_id', 'order_item_id'],
    incremental_strategy='delete+insert',
    indexes=[{'columns': ["product_id"]}, {'columns': ["seller_id"]}, {'columns': ["purchase_date_key"]}],
    post_hook=[
        "{{ primary_key(['order_id', 'order_item_id']) }}",
        "{{ foreign_key('order_id', ref('fact_orders'), 'order_id') }}",
        "{{ foreign_key('product_id', ref('dim_products'), 'product_id') }}",
        "{{ foreign_key('seller_id', ref('dim_sellers'), 'seller_id') }}",
        "{{ foreign_key('purchase_date_key', ref('dim_date'), 'date_key') }}",
        "{{ check_constraint('non_negative', 'price >= 0 and freight_value >= 0') }}"
    ]
) }}
-- depends_on: {{ ref('dim_date') }}
-- depends_on: {{ ref('dim_products') }}
-- depends_on: {{ ref('dim_sellers') }}
-- depends_on: {{ ref('fact_orders') }}
-- Grain: one row per order item (order_id, order_item_id). The natural grain for merchandise
-- value, category and seller sales analysis. Order attributes are carried as degenerate columns
-- for filtering only; never sum order-level money from this table.
with items as (
    select * from {{ ref('stg_olist__order_items') }}
)

select
    i.order_id,
    i.order_item_id,
    i.product_id,
    i.seller_id,
    {{ date_key('o.purchased_at') }}       as purchase_date_key,
    o.purchased_at,
    o.order_status,
    o.is_valid_sale,
    o.customer_state,
    s.seller_state,
    p.category_name,
    i.shipping_limit_at,
    i.price,
    i.freight_value,
    i.price + i.freight_value              as item_gmv,
    current_timestamp                      as dbt_loaded_at
from items i
inner join {{ ref('int_orders__enriched') }} o using (order_id)
left join {{ ref('stg_olist__products') }} p using (product_id)
left join {{ ref('stg_olist__sellers') }} s using (seller_id)
{% if is_incremental() %}
where o.purchased_at > (
    select coalesce(max(purchased_at), '1900-01-01'::timestamp) - interval '{{ var("incremental_lookback_days") }} days'
    from {{ this }})
{% endif %}
