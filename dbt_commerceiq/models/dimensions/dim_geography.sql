{{ config(indexes=[{'columns': ["state_code"]}], post_hook=["{{ primary_key('zip_code_prefix') }}"]) }}
-- Grain: one row per 5-digit zip code prefix observed for any customer, seller or geolocation point.
-- Coordinates are the median of all points in the prefix (an area centroid, not an address).
with prefixes as (
    select customer_zip_code_prefix as zip_code_prefix, customer_state as state_code, customer_city as city
    from {{ ref('stg_olist__customers') }}
    union all
    select seller_zip_code_prefix, seller_state, seller_city from {{ ref('stg_olist__sellers') }}
    union all
    select zip_code_prefix, state_code, city from {{ ref('int_geography__zip_centroids') }}
),
attrs as (
    select zip_code_prefix,
           mode() within group (order by state_code) as state_code,
           mode() within group (order by city)       as city
    from prefixes
    group by zip_code_prefix
)

select
    a.zip_code_prefix,
    a.city,
    a.state_code,
    s.state_name,
    s.region,
    round(z.latitude::numeric, 4)   as latitude,
    round(z.longitude::numeric, 4)  as longitude,
    z.latitude is not null          as has_coordinates,
    coalesce(z.n_points, 0)         as geolocation_points
from attrs a
left join {{ ref('brazil_states') }} s on s.state_code = a.state_code
left join {{ ref('int_geography__zip_centroids') }} z using (zip_code_prefix)
