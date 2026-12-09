{{ config(
    materialized='incremental',
    unique_key='order_id',
    incremental_strategy='delete+insert',
    on_schema_change='append_new_columns',
    indexes=[{'columns': ["purchase_date_key"]}, {'columns': ["purchased_at"]}, {'columns': ["customer_unique_id"]}, {'columns': ["customer_state", "purchase_month"]}],
    post_hook=[
        "{{ primary_key('order_id') }}",
        "{{ foreign_key('customer_unique_id', ref('dim_customers'), 'customer_unique_id') }}",
        "{{ foreign_key('purchase_date_key', ref('dim_date'), 'date_key') }}",
        "{{ foreign_key('customer_zip_code_prefix', ref('dim_geography'), 'zip_code_prefix') }}",
        "{{ check_constraint('non_negative_money', 'items_value >= 0 and freight_value >= 0 and payment_total >= 0') }}",
        "{{ check_constraint('review_score_range', 'review_score is null or review_score between 1 and 5') }}"
    ]
) }}
-- depends_on: {{ ref('dim_customers') }}
-- depends_on: {{ ref('dim_date') }}
-- depends_on: {{ ref('dim_geography') }}
-- Grain: one row per order (all statuses). Incremental: new runs re-process orders purchased within
-- var('incremental_lookback_days') of the current high-water mark (absorbs late status/delivery
-- updates) and append newer orders; delete+insert on order_id keeps the grain unique.
with orders as (
    select * from {{ ref('int_orders__enriched') }}
    {% if is_incremental() %}
    where purchased_at > (
        select coalesce(max(purchased_at), '1900-01-01'::timestamp) - interval '{{ var("incremental_lookback_days") }} days'
        from {{ this }})
    {% endif %}
)

select
    o.order_id,
    o.customer_unique_id,
    o.customer_id,
    o.customer_zip_code_prefix,
    o.customer_state,
    {{ date_key('o.purchased_at') }}                    as purchase_date_key,
    date_trunc('month', o.purchased_at)::date           as purchase_month,
    o.order_status,
    o.is_valid_sale,
    o.is_canceled_or_unavailable,
    o.purchased_at,
    o.approved_at,
    o.shipped_to_carrier_at,
    o.delivered_at,
    o.estimated_delivery_date,
    o.item_count,
    o.distinct_products,
    o.distinct_sellers,
    o.distinct_categories,
    o.items_value,
    o.freight_value,
    o.order_gmv,
    o.payment_count,
    o.payment_total,
    o.primary_payment_type,
    o.max_installments,
    o.used_voucher,
    o.primary_seller_id,
    sl.seller_state                                     as primary_seller_state,
    o.primary_category,
    o.hours_to_approval,
    o.days_approval_to_carrier,
    o.days_carrier_to_customer,
    o.delivery_days,
    o.promised_days,
    o.days_vs_estimate,
    o.delivery_status,
    o.delivery_status = 'late'                          as is_late,
    greatest(o.days_vs_estimate, 0)                     as days_late,
    round({{ haversine_km('gc.latitude', 'gc.longitude', 'gs.latitude', 'gs.longitude') }}::numeric, 1) as seller_customer_distance_km,
    o.review_score,
    o.review_records,
    o.has_review_comment,
    o.dq_carrier_before_purchase,
    o.dq_delivered_before_carrier,
    o.dq_delivered_without_date,
    o.dq_order_without_items,
    current_timestamp                                   as dbt_loaded_at
from orders o
left join {{ ref('stg_olist__sellers') }} sl on sl.seller_id = o.primary_seller_id
left join {{ ref('dim_geography') }} gc on gc.zip_code_prefix = o.customer_zip_code_prefix
left join {{ ref('dim_geography') }} gs on gs.zip_code_prefix = sl.seller_zip_code_prefix
