{{ config(indexes=[{'columns': ["calendar_date"], 'unique': true}], post_hook=["{{ primary_key('date_key') }}"]) }}
-- Grain: one row per calendar day from 2016-01-01 to 2018-12-31 (covers all order, delivery and
-- estimate dates). Brazilian national holidays and commercial events come from a seed.
with days as (
    select generate_series(date '2016-01-01', date '2018-12-31', interval '1 day')::date as calendar_date
),
events as (
    select event_date,
           string_agg(event_name, '; ' order by event_name) as event_names,
           bool_or(event_type = 'national_holiday')          as is_national_holiday,
           bool_or(event_type = 'optional_holiday')          as is_optional_holiday,
           bool_or(event_type = 'commercial_event')          as is_commercial_event
    from {{ ref('brazil_calendar_events') }}
    group by event_date
)

select
    {{ date_key('d.calendar_date') }}                    as date_key,
    d.calendar_date,
    extract(year from d.calendar_date)::int               as year,
    extract(quarter from d.calendar_date)::int            as quarter,
    extract(month from d.calendar_date)::int              as month,
    to_char(d.calendar_date, 'Mon')                       as month_short_name,
    date_trunc('month', d.calendar_date)::date            as month_start,
    date_trunc('week', d.calendar_date)::date             as week_start,
    extract(isodow from d.calendar_date)::int             as iso_day_of_week,
    trim(to_char(d.calendar_date, 'Day'))                 as day_name,
    extract(isodow from d.calendar_date) in (6, 7)        as is_weekend,
    coalesce(e.is_national_holiday, false)                as is_national_holiday,
    coalesce(e.is_optional_holiday, false)                as is_optional_holiday,
    coalesce(e.is_commercial_event, false)                as is_commercial_event,
    e.event_names,
    d.calendar_date between cast('{{ var("analysis_start_date") }}' as date)
                        and cast('{{ var("analysis_end_date") }}' as date) as is_in_analysis_window
from days d
left join events e on e.event_date = d.calendar_date
