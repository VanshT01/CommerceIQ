"""Business-level reconciliation of the built warehouse (requires `make transform` to have run)."""
import pytest
from sqlalchemy import text

pytestmark = pytest.mark.integration


def scalar(engine, sql):
    with engine.connect() as c:
        return c.execute(text(sql)).scalar()


def test_no_fan_out_order_gmv_equals_item_sum(engine):
    diff = scalar(engine, """select abs(coalesce((select sum(order_gmv) from warehouse.fact_orders), 0)
                                     - coalesce((select sum(item_gmv) from warehouse.fact_order_items), 0))""")
    assert diff < 0.01


def test_fact_orders_grain_matches_source(engine):
    assert scalar(engine, "select count(*) from warehouse.fact_orders") == scalar(engine, "select count(*) from raw.orders")
    assert scalar(engine, "select count(*) - count(distinct order_id) from warehouse.fact_orders") == 0


def test_monthly_mart_reconciles_with_facts(engine):
    diff = scalar(engine, """
        select abs((select sum(gmv) from analytics.mart_monthly_revenue)
                 - (select sum(order_gmv) from warehouse.fact_orders where is_valid_sale))""")
    assert diff < 0.01


def test_customers_counted_by_unique_id(engine):
    assert scalar(engine, "select count(*) from warehouse.dim_customers") == scalar(
        engine, "select count(distinct customer_unique_id) from raw.customers")


def test_rfm_segments_partition_customers(engine):
    assert scalar(engine, "select count(*) - count(segment) from analytics.mart_customer_rfm") == 0


def test_cohort_cells_never_exceed_observable_window(engine):
    assert scalar(engine, "select count(*) from analytics.mart_customer_cohorts where period_number > max_observable_period") == 0
    assert scalar(engine, "select count(*) from analytics.mart_customer_cohorts where retention_rate > 1 or retention_rate < 0") == 0
