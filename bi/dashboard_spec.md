# BI Dashboard Specification

The specification behind the Streamlit app (`dashboard/`), the Tableau extracts (`docs/tableau_guide.md`) and the
Excel workbook (`bi/exports/CommerceIQ_Report.xlsx`). Each metric is defined in `docs/metric_definitions.md`.

## Audience and questions
| Page | Audience | Questions answered |
|---|---|---|
| Executive Overview | leadership | How big is the marketplace, is it growing, where does GMV come from, is service quality holding up? |
| Customer Intelligence | CRM / growth | Do customers return? Which segments hold value? How do cohorts retain? |
| Products & Sellers | category and marketplace managers | Which categories drive and grow GMV? Which have poor satisfaction? Which sellers under-perform? |
| Logistics & Operations | operations | Where and when do we break the delivery promise? How does lateness relate to distance, freight and reviews? |
| Predictive Analytics | operations / planning | Which orders are at risk of arriving late? How many orders to expect in the next 4 weeks, and how accurate is that? |
| Data Quality & Statistics | analysts / data team | Can the numbers be trusted? What did validation find? What do the hypothesis tests show? |

## Filter semantics
| Filter | Applies to | Rule |
|---|---|---|
| Purchase date | Overview, Products, Logistics | order purchase date |
| Order status | same | default: all valid statuses (canceled/unavailable excluded from GMV conventions) |
| Customer region | same | the customer's region |
| Product category / seller region | same | keeps orders with ≥1 matching item; merchandise metrics count only matching items, order metrics count the order once (a banner explains this) |
| (none) | Customer Intelligence, seller scorecard, Predictive, statistics | fixed methodology (cohorts, RFM, rankings and models need complete histories). The page says so explicitly |

## Visual design rules
- One palette (navy / teal / amber / red), with red reserved for bad outcomes (late, low review, negative growth).
- KPI cards: label, value and context line. BRL with Brazilian separators (`R$ 15.683.707`, `R$ 160,18`).
- Incomplete months are grey and never used for growth. Censored cohort cells are blank.
- Every chart has a title that states the measure and unit. Methodological caveats sit next to the chart, not in a footnote.
- Empty states explain what to run (`make analytics`, `make train`) instead of failing.

## Data and performance
- `postgres` backend: marts and pseudonymised explorer queries are cached with `st.cache_data` (1 h TTL); filters run on
  in-memory frames.
- `demo` backend: precomputed Parquet in `data/demo`, with no database and no personal data. Used for the public demo.
- Measured access times are in `reports/benchmarks.md`.
