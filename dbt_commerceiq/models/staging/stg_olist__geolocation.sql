-- Grain: one row per source geolocation point, restricted to Brazil's bounding box
-- (31 points fall outside it and are excluded as implausible).
select
    lpad(trim(geolocation_zip_code_prefix), 5, '0') as zip_code_prefix,
    geolocation_lat                                  as latitude,
    geolocation_lng                                  as longitude,
    lower(trim(geolocation_city))                    as city,
    upper(trim(geolocation_state))                   as state_code
from {{ source('olist', 'geolocation') }}
where geolocation_lat between -34.0 and 5.5
  and geolocation_lng between -74.5 and -28.5
