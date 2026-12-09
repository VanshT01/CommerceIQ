{{ config(materialized="table") }}
-- Grain: one row per 5-digit zip code prefix. Median coordinates of all geolocation points for
-- the prefix (robust to outliers). Used only for aggregated geography and distance proxies.
select
    zip_code_prefix,
    percentile_cont(0.5) within group (order by latitude)  as latitude,
    percentile_cont(0.5) within group (order by longitude) as longitude,
    mode() within group (order by state_code)              as state_code,
    mode() within group (order by city)                    as city,
    count(*)                                               as n_points
from {{ ref('stg_olist__geolocation') }}
group by zip_code_prefix
