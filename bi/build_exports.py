"""Publish step: recommendations, markdown reports, Tableau extracts, Excel workbook, demo dataset.

    python -m bi.build_exports
"""
from __future__ import annotations

import json

from analytics import recommendations
from bi import data_dictionary, demo_data, excel_report, reports, tableau_extracts
from commerceiq.config import PROJECT_ROOT
from commerceiq.logging import get_logger

log = get_logger("bi")


def main() -> dict:
    recs = recommendations.run()
    report_paths = reports.build()
    reports.update_readme()
    data_dictionary.build()
    bi_dir = PROJECT_ROOT / "bi" / "exports"
    dictionary = tableau_extracts.build(bi_dir / "tableau")
    xlsx = excel_report.build(bi_dir / "CommerceIQ_Report.xlsx")
    demo = demo_data.build()
    out = {"recommendations": len(recs), "reports": [str(p) for p in report_paths],
           "tableau_extracts": int(dictionary["extract"].nunique()), "excel": str(xlsx), "demo_tables": len(demo["tables"])}
    log.info("exports published", extra=out)
    print(json.dumps(out, indent=2))
    return out


if __name__ == "__main__":
    main()
