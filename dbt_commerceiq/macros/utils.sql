{#- Small, adapter-aware helpers used across models. -#}

{% macro batch_filter(timestamp_column) -%}
  {#- Chronological batch simulation: hide rows on/after var('batch_end_date') when it is set. -#}
  {%- if var('batch_end_date', none) -%}
    {{ timestamp_column }} < cast('{{ var("batch_end_date") }}' as timestamp)
  {%- else -%}
    1 = 1
  {%- endif -%}
{%- endmacro %}

{% macro days_between(start_ts, end_ts) -%}
  {#- Fractional days between two timestamps (NULL-safe). -#}
  {%- if target.type == 'snowflake' -%}
    (datediff('second', {{ start_ts }}, {{ end_ts }}) / 86400.0)
  {%- else -%}
    (extract(epoch from ({{ end_ts }} - {{ start_ts }})) / 86400.0)
  {%- endif -%}
{%- endmacro %}

{% macro months_between(start_month, end_month) -%}
  {#- Whole calendar months between two month-start dates. -#}
  ((extract(year from {{ end_month }}) - extract(year from {{ start_month }})) * 12
   + (extract(month from {{ end_month }}) - extract(month from {{ start_month }})))::int
{%- endmacro %}

{% macro haversine_km(lat1, lng1, lat2, lng2) -%}
  {#- Great-circle (straight-line) distance in km. NOT road/route distance. -#}
  (2 * 6371.0 * asin(sqrt(
      power(sin(radians({{ lat2 }} - {{ lat1 }}) / 2), 2)
      + cos(radians({{ lat1 }})) * cos(radians({{ lat2 }})) * power(sin(radians({{ lng2 }} - {{ lng1 }}) / 2), 2)
  )))
{%- endmacro %}

{% macro safe_divide(numerator, denominator) -%}
  ({{ numerator }})::numeric / nullif({{ denominator }}, 0)
{%- endmacro %}

{% macro date_key(ts) -%}
  (to_char({{ ts }}, 'YYYYMMDD'))::int
{%- endmacro %}

{% macro valid_sale_statuses() -%}
  {#- Statuses counted as marketplace sales (GMV). canceled/unavailable orders never shipped. -#}
  ('delivered', 'shipped', 'invoiced', 'processing', 'approved', 'created')
{%- endmacro %}
