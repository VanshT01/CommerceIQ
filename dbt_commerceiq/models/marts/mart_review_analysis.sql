{{ config(post_hook=["{{ primary_key(['purchase_month', 'delivery_bucket', 'review_score']) }}"]) }}
-- Grain: one row per (purchase month, delivery-vs-promise bucket, review score) over reviewed,
-- valid-sale orders. Each order contributes its single primary (latest) review.
with o as (
    select purchase_month, review_score,
        case
            when delivery_status = 'not_delivered' then '8. Not delivered'
            when days_vs_estimate is null then '8. Not delivered'
            when days_vs_estimate <= -7 then '1. 7+ days early'
            when days_vs_estimate < 0  then '2. 1-6 days early'
            when days_vs_estimate = 0  then '3. On promised day'
            when days_vs_estimate <= 3 then '4. 1-3 days late'
            when days_vs_estimate <= 7 then '5. 4-7 days late'
            when days_vs_estimate <= 14 then '6. 8-14 days late'
            else '7. 15+ days late'
        end as delivery_bucket
    from {{ ref('fact_orders') }}
    where is_valid_sale and review_score is not null
)

select purchase_month, delivery_bucket, review_score, count(*) as orders
from o
group by 1, 2, 3
