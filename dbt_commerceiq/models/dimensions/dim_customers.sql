{{ config(indexes=[{'columns': ["customer_state"]}], post_hook=["{{ primary_key('customer_unique_id') }}"]) }}
-- Grain: one row per PERSON (customer_unique_id). Location attributes are taken from the person's
-- most recent order (type-1 overwrite). Lifetime attributes cover valid (non-canceled) orders.
with orders as (
    select o.*, row_number() over (partition by customer_unique_id order by purchased_at desc, order_id) as recency_rank
    from {{ ref('int_orders__enriched') }} o
),
latest as (select * from orders where recency_rank = 1),
lifetime as (
    select customer_unique_id,
           count(*)                         as lifetime_orders,
           min(purchased_at)                as first_purchase_at,
           max(purchased_at)                as last_purchase_at,
           sum(order_gmv)                   as lifetime_gmv
    from orders where is_valid_sale
    group by customer_unique_id
)

select
    l.customer_unique_id,
    l.customer_zip_code_prefix,
    l.customer_city,
    l.customer_state,
    s.region                                   as customer_region,
    coalesce(lt.lifetime_orders, 0)            as lifetime_valid_orders,
    lt.first_purchase_at,
    lt.last_purchase_at,
    coalesce(lt.lifetime_gmv, 0)               as lifetime_gmv,
    case when coalesce(lt.lifetime_orders, 0) = 0 then 'no_valid_orders'
         when lt.lifetime_orders = 1 then 'one_time'
         else 'repeat' end                     as customer_type
from latest l
left join lifetime lt using (customer_unique_id)
left join {{ ref('brazil_states') }} s on s.state_code = l.customer_state
