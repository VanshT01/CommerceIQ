-- Grain: one row per product. Fixes the source "lenght" typos and translates categories.
with translation as (
    select product_category_name, product_category_name_english from {{ source('olist', 'category_translation') }}
    union all
    select o.product_category_name, o.product_category_name_english
    from {{ ref('category_translation_overrides') }} o
    where o.product_category_name not in (select product_category_name from {{ source('olist', 'category_translation') }})
)

select
    p.product_id,
    coalesce(p.product_category_name, 'sem_categoria')                         as category_name_pt,
    coalesce(t.product_category_name_english, 'unknown')                       as category_name,
    initcap(replace(coalesce(t.product_category_name_english, 'unknown'), '_', ' ')) as category_label,
    p.product_name_lenght::int        as product_name_length,
    p.product_description_lenght::int as product_description_length,
    p.product_photos_qty::int         as product_photos_qty,
    p.product_weight_g                as weight_g,
    p.product_length_cm               as length_cm,
    p.product_height_cm               as height_cm,
    p.product_width_cm                as width_cm,
    p.product_length_cm * p.product_height_cm * p.product_width_cm as volume_cm3
from {{ source('olist', 'products') }} p
left join translation t
    on t.product_category_name = coalesce(p.product_category_name, 'sem_categoria')
