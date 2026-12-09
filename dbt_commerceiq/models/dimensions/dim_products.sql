{{ config(indexes=[{'columns': ["category_name"]}], post_hook=["{{ primary_key('product_id') }}"]) }}
-- Grain: one row per product.
select
    product_id,
    category_name,
    category_name_pt,
    category_label,
    product_name_length,
    product_description_length,
    product_photos_qty,
    weight_g,
    length_cm,
    height_cm,
    width_cm,
    volume_cm3,
    case when weight_g is null then 'unknown'
         when weight_g < 500 then 'light (<0.5kg)'
         when weight_g < 2000 then 'medium (0.5-2kg)'
         when weight_g < 10000 then 'heavy (2-10kg)'
         else 'bulky (10kg+)' end as weight_class
from {{ ref('stg_olist__products') }}
