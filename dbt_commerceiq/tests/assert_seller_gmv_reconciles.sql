-- Seller attribution: seller-level GMV must add up to category-level GMV and to item-grain facts
-- for the analysis window (exact attribution, no double counting of multi-seller orders).
with s as (select round(sum(gmv), 2) as v from {{ ref('mart_seller_performance') }}),
     c as (select round(sum(gmv), 2) as v from {{ ref('mart_category_performance') }}),
     f as (select round(sum(item_gmv), 2) as v from {{ ref('fact_order_items') }}
           where is_valid_sale and purchased_at >= cast('{{ var("analysis_start_date") }}' as date)
             and purchased_at < cast('{{ var("analysis_end_date") }}' as date) + 1)
select * from s, c, f where abs(s.v - f.v) > 0.01 or abs(c.v - f.v) > 0.01
