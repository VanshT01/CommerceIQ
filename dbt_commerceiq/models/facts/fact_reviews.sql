{{ config(indexes=[{'columns': ["order_id"]}], post_hook=[
    "{{ primary_key(['review_id', 'order_id']) }}",
    "{{ foreign_key('order_id', ref('fact_orders'), 'order_id') }}",
    "{{ check_constraint('score_range', 'review_score between 1 and 5') }}"
]) }}
-- depends_on: {{ ref('fact_orders') }}
-- Grain: one row per (review_id, order_id) as in the source. is_order_primary_review marks the
-- single review used for order-level satisfaction (latest answered), avoiding double counting.
select
    r.review_id,
    r.order_id,
    {{ date_key('r.review_created_at') }}                   as review_date_key,
    r.review_score,
    r.has_comment_title,
    r.has_comment_message,
    r.comment_length,
    r.review_created_at,
    r.review_answered_at,
    {{ days_between('r.review_created_at', 'r.review_answered_at') }} as days_to_answer,
    s.latest_review_id = r.review_id                        as is_order_primary_review
from {{ ref('stg_olist__reviews') }} r
inner join {{ ref('int_orders__review_summary') }} s using (order_id)
