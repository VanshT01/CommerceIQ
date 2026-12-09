-- Grain: one row per reviewed order. When an order has several review records, the most recently
-- answered one is treated as the order's satisfaction score (documented in docs/data_quality.md).
with ranked as (
    select *,
        row_number() over (partition by order_id
                           order by review_answered_at desc nulls last, review_created_at desc, review_id) as rn,
        count(*) over (partition by order_id) as review_records
    from {{ ref('stg_olist__reviews') }}
)

select
    order_id,
    review_id            as latest_review_id,
    review_score,
    has_comment_message  as has_review_comment,
    review_created_at,
    review_answered_at,
    review_records
from ranked
where rn = 1
