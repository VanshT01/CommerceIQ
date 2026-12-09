-- RFM segments must form a complete partition: every customer in the overview has exactly one
-- segment, scores are within range, and the F tier is consistent with observed orders.
select o.customer_unique_id
from {{ ref('mart_customer_overview') }} o
left join {{ ref('mart_customer_rfm') }} r using (customer_unique_id)
where r.customer_unique_id is null
   or r.segment is null
   or r.r_score not between 1 and 5 or r.m_score not between 1 and 5
   or (r.f_score = 1) <> (o.observed_orders = 1)
