# Data Quality

The generated, always-current report is **`reports/data_quality_report.md`** (and `.json`). It is rebuilt by
`python -m ingestion.pipeline validate` and is shown on the dashboard's *Data Quality & Statistics* page. This
document describes the **framework** and the decisions taken for each finding.

## Checks

| Stage | Check | Outcome on failure |
|---|---|---|
| Discovery | all 9 expected files present; unexpected CSVs listed | hard failure / warning |
| Header | expected columns present (extra columns ignored and logged) | hard failure |
| Types | every column read as text and converted explicitly (string / int / float / timestamp `%Y-%m-%d %H:%M:%S`) | row quarantined: `invalid_<type>:<col>` |
| Required | key and required columns not null | row quarantined: `missing_required:<col>` |
| Domain | negative price / freight / payment, review score outside 1-5, negative product dimensions | row quarantined |
| Plausibility | timestamp ordering, delivered status without a date, points outside Brazil's bounding box, zero freight, `not_defined` payment type | **flagged and kept**: counted, documented and handled downstream |
| Keys | duplicate natural keys (keep first) | duplicates quarantined |
| Referential | orders→customers, items→orders/products/sellers, payments/reviews→orders (*error*); products→translation (*warn*) | error-severity orphans quarantined; warn-severity orphans reported |
| Volume | rejected share per source > 1% | **pipeline blocked** |
| dbt | not_null, unique, relationships, accepted_values, custom generic tests, 9 singular reconciliation tests | `dbt build` fails (the known 23 timestamp anomalies are `warn`) |

Quarantined rows keep their original string values, row number, reason, checksum and run id, both in
`data/quarantine/<run_id>/` and in `audit.quarantine_records`.

## Findings on the real dataset and the decisions taken

| Finding | Decision |
|---|---|
| 0 rows rejected across all 9 files | The source is clean at the type and domain level. Every check still runs on every load |
| `review_id` is not unique (789 IDs span several orders; 547 orders have several reviews) | Raw key = (review_id, order_id). Each order uses its latest-answered review |
| Geolocation: about 1.0M points, ~26% exact duplicates, 31 points outside Brazil, no natural key | Kept raw (row number as key). Centroids use the median of in-bbox points per zip prefix |
| 610 products with no category; 13 products in 2 categories with no English translation | Mapped to `unknown`; seed `category_translation_overrides.csv` supplies translations |
| 166 orders handed to carrier before purchase; 23 delivered before carrier hand-off | Flagged in `fact_orders.dq_*`; the stage durations affected are nulled; dbt test at `warn` |
| 8 orders `delivered` without a delivery date; 6 with a delivery date on a non-delivered status | Excluded from delivery metrics |
| 775 orders without items; 1 without payments | Kept in `fact_orders` (status analysis); GMV is 0, so they do not affect revenue |
| `customer_id` ≠ person (99,441 ids for 96,096 people) | All longitudinal analysis uses `customer_unique_id` |
| Purchases span 2016-09 → 2018-10 with sparse/truncated edges | Analysis window 2017-01 → 2018-08; unreliable months detected automatically |

## Privacy

The raw data contains no names or contact details, but it has zip-code prefixes, cities and precise
geolocation. Published outputs (demo dataset, Tableau/Excel extracts, figures) contain **state-level geography
only** and **pseudonymous integer keys**: a dense rank of a salted MD5, where the salt is random per build and never stored.
`bi.demo_data.validate_demo_dataset` fails the build if an identifying column appears, and unit tests cover it.
