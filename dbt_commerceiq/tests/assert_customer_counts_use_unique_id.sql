-- customer_unique_id vs customer_id: the number of people in dim_customers must equal the distinct
-- customer_unique_id count in the source, and be strictly smaller than the customer_id count
-- (otherwise repeat purchasing would be invisible).
{% if not var('batch_end_date', none) %}
with s as (select count(distinct customer_unique_id) as people, count(*) as records from {{ source('olist', 'customers') }}),
     d as (select count(*) as n from {{ ref('dim_customers') }})
select * from s, d where d.n <> s.people or s.people >= s.records
{% else %}
select 1 where false
{% endif %}
