-- Grain: one row per (review_id, order_id). Free text is reduced to presence/length flags;
-- raw review text is not propagated into the warehouse.
select
    r.review_id,
    r.order_id,
    r.review_score::int                                           as review_score,
    r.review_comment_title is not null                            as has_comment_title,
    r.review_comment_message is not null                          as has_comment_message,
    coalesce(length(r.review_comment_message), 0)                 as comment_length,
    r.review_creation_date                                        as review_created_at,
    r.review_answer_timestamp                                     as review_answered_at
from {{ source('olist', 'order_reviews') }} r
inner join {{ ref('stg_olist__orders') }} o using (order_id)
