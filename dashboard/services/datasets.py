"""Catalogue of every dataset the dashboard reads.

In `postgres` mode each SQL query runs against the warehouse; in `demo` mode the same queries were
executed once by `bi/demo_data.py` and saved as Parquet in data/demo. Only aggregates and
pseudonymous keys are exposed: customer_unique_id and order_id are replaced by integers assigned
in a salted-hash order, so the demo cannot be linked back to the source records. Geography is
exposed at state level only.
"""
from __future__ import annotations

MART_TABLES = [
    "mart_daily_revenue", "mart_monthly_revenue", "mart_customer_cohorts", "mart_category_performance",
    "mart_category_monthly", "mart_seller_performance", "mart_delivery_performance", "mart_geographic_performance",
    "mart_payment_analysis", "mart_review_analysis", "mart_executive_kpis",
]

# :salt is bound at query time (random per demo build, constant in postgres mode).
ORDER_EXPLORER_SQL = """
select dense_rank() over (order by md5(o.order_id || :salt))              as order_key,
       dense_rank() over (order by md5(o.customer_unique_id || :salt))    as customer_key,
       o.purchased_at::date as purchase_date, o.purchase_month, o.order_status, o.is_valid_sale,
       o.customer_state, s.region as customer_region, o.primary_seller_state as seller_state,
       ss.region as seller_region, o.primary_category, o.item_count, o.order_gmv, o.items_value,
       o.freight_value, o.payment_total, o.primary_payment_type, o.delivery_status, o.is_late,
       o.delivery_days, o.promised_days, o.days_late, o.review_score,
       o.seller_customer_distance_km as distance_km
from warehouse.fact_orders o
left join staging.brazil_states s on s.state_code = o.customer_state
left join staging.brazil_states ss on ss.state_code = o.primary_seller_state
"""

ITEM_EXPLORER_SQL = """
with keys as (
    select order_id, dense_rank() over (order by md5(order_id || :salt)) as order_key from warehouse.fact_orders
)
select k.order_key,
       i.purchased_at::date as purchase_date, i.order_status, i.is_valid_sale, i.category_name,
       i.customer_state, cs.region as customer_region, i.seller_state, ss.region as seller_region,
       i.price, i.freight_value, i.item_gmv
from warehouse.fact_order_items i
join keys k on k.order_id = i.order_id
left join staging.brazil_states cs on cs.state_code = i.customer_state
left join staging.brazil_states ss on ss.state_code = i.seller_state
"""

AUDIT_QUERIES = {
    "audit_ingestion": """
        select distinct on (source_name) source_name, source_file, file_checksum, run_id, started_at, finished_at,
               rows_read, rows_loaded, rows_rejected, rows_inserted, rows_updated, rows_deleted, duration_s, status
        from audit.ingestion_file_audit where status in ('success', 'skipped_unchanged', 'failed')
        order by source_name, audit_id desc""",
    "audit_pipeline_runs": """
        select run_id, trigger, status, started_at, finished_at, error_message
        from audit.pipeline_runs order by started_at desc limit 25""",
    "audit_dbt_results": """
        with latest as (select command, max(generated_at) as g from audit.dbt_results group by command)
        select r.command, r.unique_id, r.resource_type, r.status, r.failures, r.execution_time, r.message, r.generated_at
        from audit.dbt_results r join latest l on l.command = r.command and l.g = r.generated_at""",
    "warehouse_row_counts": """
        select table_schema as schema_name, table_name,
               (xpath('/row/c/text()', query_to_xml(format('select count(*) as c from %I.%I', table_schema, table_name),
                                                     false, true, '')))[1]::text::bigint as row_count
        from information_schema.tables
        where table_schema in ('raw', 'warehouse', 'analytics') and table_type = 'BASE TABLE'
        order by 1, 2""",
}
