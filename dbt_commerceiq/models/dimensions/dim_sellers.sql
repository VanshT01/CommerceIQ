{{ config(indexes=[{'columns': ["seller_state"]}], post_hook=["{{ primary_key('seller_id') }}"]) }}
-- Grain: one row per seller.
with activity as (
    select seller_id, min(purchased_at) as first_sale_at, max(purchased_at) as last_sale_at
    from {{ ref('int_sellers__order_outcomes') }}
    where is_valid_sale
    group by seller_id
)

select
    s.seller_id,
    s.seller_zip_code_prefix,
    s.seller_city,
    s.seller_state,
    st.region          as seller_region,
    a.first_sale_at,
    a.last_sale_at
from {{ ref('stg_olist__sellers') }} s
left join activity a using (seller_id)
left join {{ ref('brazil_states') }} st on st.state_code = s.seller_state
