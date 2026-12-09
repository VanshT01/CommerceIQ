-- Cohort invariants: period 0 retention is exactly 100%, every rate is within [0, 1], no row lies
-- beyond the observable horizon (right-censoring), and cumulative repeat rate never decreases.
select cohort_month, period_number, 'bad rate or censoring' as issue
from {{ ref('mart_customer_cohorts') }}
where (period_number = 0 and retention_rate <> 1)
   or retention_rate < 0 or retention_rate > 1
   or period_number > max_observable_period
   or activity_month > cast('{{ var("analysis_end_date") }}' as date)
union all
select cohort_month, period_number, 'cumulative repeat rate decreased'
from (
    select *, lag(cumulative_repeat_rate) over (partition by cohort_month order by period_number) as prev
    from {{ ref('mart_customer_cohorts') }}
) x where cumulative_repeat_rate < prev
