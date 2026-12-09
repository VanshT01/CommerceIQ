-- Mart consistency: monthly GMV sums to the fact-table GMV of valid orders, and the monthly and
-- daily marts agree (no rows lost or duplicated by the date spine joins).
with f as (select round(sum(order_gmv), 2) as v from {{ ref('fact_orders') }} where is_valid_sale),
     m as (select round(sum(gmv), 2) as v from {{ ref('mart_monthly_revenue') }}),
     d as (select round(sum(gmv), 2) as v from {{ ref('mart_daily_revenue') }})
select f.v as facts, m.v as monthly, d.v as daily from f, m, d
where abs(f.v - m.v) > 0.01 or abs(m.v - d.v) > 0.01
