{% test non_negative(model, column_name) %}
select * from {{ model }} where {{ column_name }} < 0
{% endtest %}

{% test value_between(model, column_name, min_value, max_value) %}
select * from {{ model }} where {{ column_name }} < {{ min_value }} or {{ column_name }} > {{ max_value }}
{% endtest %}

{% test timestamps_in_order(model, column_name, later_column) %}
{#- Fails for rows where the earlier event happens after the later one (NULLs ignored). -#}
select * from {{ model }}
where {{ column_name }} is not null and {{ later_column }} is not null and {{ column_name }} > {{ later_column }}
{% endtest %}

{% test unique_combination(model, combination_of_columns) %}
select {{ combination_of_columns | join(', ') }}, count(*) as n
from {{ model }}
group by {{ combination_of_columns | join(', ') }}
having count(*) > 1
{% endtest %}

{% test row_count_matches(model, compare_model, compare_filter='1=1', model_filter='1=1') %}
with a as (select count(*) as n from {{ model }} where {{ model_filter }}),
     b as (select count(*) as n from {{ compare_model }} where {{ compare_filter }})
select a.n as model_rows, b.n as compare_rows from a cross join b where a.n <> b.n
{% endtest %}
