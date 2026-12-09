"""Professional Excel workbook (openpyxl): formatted tables, native charts, conditional formatting,
live formulas and a data dictionary.

openpyxl cannot create native PivotTables, so sheets are structured as pivot-ready Excel Tables
(one header row, one record per row, autofilter enabled) rather than claiming to contain pivots.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.formatting.rule import ColorScaleRule, DataBarRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

from analytics.common import load_frame
from commerceiq.db import read_sql

NAVY = "1F3A5F"
BRL_FMT = '"R$" #,##0.00'
BRL0_FMT = '"R$" #,##0'
PCT_FMT = "0.0%"
HEADER_FONT = Font(bold=True, color="FFFFFF")


def _title(ws, text: str, sub: str) -> None:
    ws["A1"] = text
    ws["A1"].font = Font(bold=True, size=14, color=NAVY)
    ws["A2"] = sub
    ws["A2"].font = Font(italic=True, color="666666")


def _write_table(ws, df: pd.DataFrame, start_row: int, name: str, formats: dict[str, str] | None = None) -> tuple[int, int]:
    formats = formats or {}
    for j, col in enumerate(df.columns, start=1):
        c = ws.cell(row=start_row, column=j, value=col)
        c.font = HEADER_FONT
        c.fill = PatternFill("solid", fgColor=NAVY)
        c.alignment = Alignment(wrap_text=True)
    for i, row in enumerate(df.itertuples(index=False), start=start_row + 1):
        for j, v in enumerate(row, start=1):
            if isinstance(v, pd.Timestamp):
                v = v.to_pydatetime()
            elif pd.isna(v) if not isinstance(v, (list, dict)) else False:
                v = None
            ws.cell(row=i, column=j, value=v)
    end_row = start_row + len(df)
    for j, col in enumerate(df.columns, start=1):
        letter = get_column_letter(j)
        if col in formats:
            for r in range(start_row + 1, end_row + 1):
                ws[f"{letter}{r}"].number_format = formats[col]
        ws.column_dimensions[letter].width = max(12, min(40, len(str(col)) + 4))
    ref = f"A{start_row}:{get_column_letter(len(df.columns))}{end_row}"
    t = Table(displayName=name, ref=ref)
    t.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
    ws.add_table(t)
    ws.freeze_panes = ws.cell(row=start_row + 1, column=1)
    return start_row, end_row


def build(path: Path) -> Path:
    wb = Workbook()

    # ---- Executive KPI summary (with live formulas) ------------------------------------------
    ws = wb.active
    ws.title = "Executive KPIs"
    _title(ws, "CommerceIQ - Executive KPI Summary", "Historical Olist marketplace data (Brazil). Amounts in BRL. GMV = item price + freight of non-canceled orders; not Olist revenue.")
    k = read_sql("""select period_scope, start_date, end_date, gmv, item_sales_value, freight_value, payments_observed,
                           valid_orders, canceled_orders, unique_customers, on_time_rate, avg_review_score
                    from analytics.mart_executive_kpis order by start_date""")
    s, e = _write_table(ws, k, 4, "ExecKPIs", {"gmv": BRL0_FMT, "item_sales_value": BRL0_FMT, "freight_value": BRL0_FMT,
                                                "payments_observed": BRL0_FMT, "on_time_rate": PCT_FMT, "avg_review_score": "0.00"})
    n = len(k.columns)
    ws.cell(row=s, column=n + 1, value="aov_formula").font = HEADER_FONT
    ws.cell(row=s, column=n + 1).fill = PatternFill("solid", fgColor=NAVY)
    ws.cell(row=s, column=n + 2, value="freight_share_formula").font = HEADER_FONT
    ws.cell(row=s, column=n + 2).fill = PatternFill("solid", fgColor=NAVY)
    for r in range(s + 1, e + 1):
        ws.cell(row=r, column=n + 1, value=f"=IFERROR(D{r}/H{r},\"\")").number_format = BRL_FMT
        ws.cell(row=r, column=n + 2, value=f"=IFERROR(F{r}/D{r},\"\")").number_format = PCT_FMT
    ws.cell(row=e + 2, column=1, value="AOV and freight share are live Excel formulas computed from the table columns.").font = Font(italic=True)

    # ---- Revenue trends --------------------------------------------------------------------------
    ws = wb.create_sheet("Revenue Trends")
    _title(ws, "Monthly marketplace performance", "Growth columns are blank when either month is incomplete/sparse (see comparison_note).")
    m = read_sql("""select month, valid_orders, gmv, avg_order_value, new_customers, returning_customers,
                           gmv_mom_growth, gmv_yoy_growth, is_reliable, comparison_note
                    from analytics.mart_monthly_revenue order by month""")
    s, e = _write_table(ws, m, 4, "MonthlyRevenue", {"gmv": BRL0_FMT, "avg_order_value": BRL_FMT, "gmv_mom_growth": PCT_FMT,
                                                      "gmv_yoy_growth": PCT_FMT, "month": "yyyy-mm"})
    ws.cell(row=s, column=11, value="gmv_share_of_total").font = HEADER_FONT
    ws.cell(row=s, column=11).fill = PatternFill("solid", fgColor=NAVY)
    for r in range(s + 1, e + 1):
        ws.cell(row=r, column=11, value=f"=C{r}/SUM($C${s + 1}:$C${e})").number_format = PCT_FMT
    ws.conditional_formatting.add(f"G{s + 1}:G{e}", ColorScaleRule(start_type="num", start_value=-0.3, start_color="F8696B",
                                                                   mid_type="num", mid_value=0, mid_color="FFFFFF",
                                                                   end_type="num", end_value=0.3, end_color="63BE7B"))
    ch = LineChart()
    ch.title, ch.y_axis.title, ch.height, ch.width = "Monthly GMV (BRL)", "GMV", 8, 22
    ch.add_data(Reference(ws, min_col=3, min_row=s, max_row=e), titles_from_data=True)
    ch.set_categories(Reference(ws, min_col=1, min_row=s + 1, max_row=e))
    ws.add_chart(ch, "M4")

    # ---- Customer segmentation -------------------------------------------------------------------
    ws = wb.create_sheet("Customer Segments")
    _title(ws, "RFM customer segments", "Observed historical spend (not predicted CLV). Reference date 2018-09-01.")
    seg = load_frame("rfm_segment_summary")[["segment", "customers", "customer_share", "observed_gmv", "gmv_share",
                                             "avg_order_value", "avg_orders", "avg_recency_days", "recommended_action"]]
    s, e = _write_table(ws, seg, 4, "Segments", {"customer_share": PCT_FMT, "gmv_share": PCT_FMT, "observed_gmv": BRL0_FMT,
                                                  "avg_order_value": BRL_FMT, "avg_orders": "0.00", "avg_recency_days": "0"})
    ws.column_dimensions["I"].width = 80
    ws.conditional_formatting.add(f"E{s + 1}:E{e}", DataBarRule(start_type="min", end_type="max", color="2F7F86"))
    bc = BarChart()
    bc.title, bc.height, bc.width = "Share of customers vs share of GMV", 8, 18
    bc.add_data(Reference(ws, min_col=3, min_row=s, max_row=e), titles_from_data=True)
    bc.add_data(Reference(ws, min_col=5, min_row=s, max_row=e), titles_from_data=True)
    bc.set_categories(Reference(ws, min_col=1, min_row=s + 1, max_row=e))
    ws.add_chart(bc, f"A{e + 3}")

    # ---- Category performance --------------------------------------------------------------------
    ws = wb.create_sheet("Category Performance")
    _title(ws, "Product category performance (2017-01 to 2018-08)", "Item-grain GMV; late rate / review are order-level and not additive across categories.")
    c = read_sql("""select category_label, gmv_rank, orders, items_sold, gmv, gmv_share, cumulative_gmv_share, avg_item_price,
                           gmv_growth_jan_aug_yoy, late_rate, avg_review_score, low_review_share
                    from analytics.mart_category_performance order by gmv desc""")
    s, e = _write_table(ws, c, 4, "Categories", {"gmv": BRL0_FMT, "gmv_share": PCT_FMT, "cumulative_gmv_share": PCT_FMT,
                                                  "avg_item_price": BRL_FMT, "gmv_growth_jan_aug_yoy": PCT_FMT, "late_rate": PCT_FMT,
                                                  "avg_review_score": "0.00", "low_review_share": PCT_FMT})
    ws.conditional_formatting.add(f"E{s + 1}:E{e}", DataBarRule(start_type="min", end_type="max", color="1F3A5F"))
    ws.conditional_formatting.add(f"K{s + 1}:K{e}", ColorScaleRule(start_type="min", start_color="F8696B", mid_type="percentile",
                                                                   mid_value=50, mid_color="FFEB84", end_type="max", end_color="63BE7B"))

    # ---- Seller performance ----------------------------------------------------------------------
    ws = wb.create_sheet("Seller Performance")
    _title(ws, "Seller scorecard (ranked sellers: >= 30 attributable delivered orders)",
           "Composite = 35% on-time + 35% review + 15% hand-off + 15% non-cancellation (percentile ranks).")
    sp = read_sql("""select seller_id, seller_state, orders, gmv, attributable_delivered_orders, on_time_rate, avg_delivery_days,
                            avg_review_score, late_handoff_rate, cancel_rate, composite_score, composite_rank, performance_tier
                     from analytics.mart_seller_performance where is_rankable order by composite_rank""")
    s, e = _write_table(ws, sp, 4, "Sellers", {"gmv": BRL0_FMT, "on_time_rate": PCT_FMT, "avg_delivery_days": "0.0",
                                                "avg_review_score": "0.00", "late_handoff_rate": PCT_FMT, "cancel_rate": PCT_FMT,
                                                "composite_score": "0.0"})
    ws.conditional_formatting.add(f"K{s + 1}:K{e}", ColorScaleRule(start_type="min", start_color="F8696B", end_type="max", end_color="63BE7B"))

    # ---- Logistics -------------------------------------------------------------------------------
    ws = wb.create_sheet("Logistics")
    _title(ws, "Delivery performance by customer state", "Late = delivered after the promised date. Distance = straight-line proxy.")
    g = read_sql("""select state_code, state_name, region, orders, gmv, late_rate, avg_delivery_days, avg_freight_per_order,
                           freight_to_item_ratio, avg_distance_km, avg_review_score
                    from analytics.mart_geographic_performance order by orders desc""")
    s, e = _write_table(ws, g, 4, "Logistics", {"gmv": BRL0_FMT, "late_rate": PCT_FMT, "avg_delivery_days": "0.0",
                                                 "avg_freight_per_order": BRL_FMT, "freight_to_item_ratio": PCT_FMT,
                                                 "avg_distance_km": "#,##0", "avg_review_score": "0.00"})
    ws.conditional_formatting.add(f"F{s + 1}:F{e}", ColorScaleRule(start_type="min", start_color="63BE7B", end_type="max", end_color="F8696B"))
    bc = BarChart()
    bc.title, bc.height, bc.width = "Late-delivery rate by state", 8, 22
    bc.add_data(Reference(ws, min_col=6, min_row=s, max_row=e), titles_from_data=True)
    bc.set_categories(Reference(ws, min_col=1, min_row=s + 1, max_row=e))
    ws.add_chart(bc, "M4")

    # ---- Data dictionary -------------------------------------------------------------------------
    ws = wb.create_sheet("Data Dictionary")
    _title(ws, "Data dictionary", "Grain and column definitions of the BI extracts (from dbt model documentation).")
    dd_path = path.parent / "tableau" / "data_dictionary.csv"
    dd = pd.read_csv(dd_path) if dd_path.exists() else pd.DataFrame(columns=["extract", "column", "description"])
    _write_table(ws, dd, 4, "Dictionary")
    ws.column_dimensions["E"].width = 90

    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path
