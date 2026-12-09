-- Valid date sequence: for delivered orders, purchase <= approval and purchase <= delivery,
-- and the promised date is never before the purchase date.
select order_id
from {{ ref('fact_orders') }}
where (approved_at < purchased_at)
   or (delivered_at < purchased_at)
   or (estimated_delivery_date < purchased_at::date)
