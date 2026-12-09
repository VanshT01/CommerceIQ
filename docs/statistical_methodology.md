# Statistical Methodology

Generated results: `reports/statistical_report.md` and `data/exports/analytics/statistical_results.json`.

## Principles
- **Observational data.** Every result is an association. Confounders are listed for each test. Nothing is
  described as a causal effect.
- **Effect sizes and CIs first.** With n of about 95k, p-values are effectively zero for tiny effects. Cliff's delta,
  risk differences, odds ratios and their CIs carry the conclusion.
- **Assumption-appropriate tests.** Review scores are ordinal (1-5) and heavily skewed, so rank-based tests and
  ordinal regression are used rather than t-tests on means. Welch mean differences are shown only for interpretability.
- **Multiplicity.** H3 runs several comparisons, so Holm correction is applied, and the H1 test family is also
  Holm-adjusted.

## H1: Late delivery vs review score
Population: delivered orders in the analysis window with a review and both delivery and estimated dates.
- Mann-Whitney U (two-sided). Effect size: **Cliff's delta**, computed exactly from score counts, with a 95% CI
  from a 2,000-sample multinomial bootstrap.
- Chi-square test of independence on the 2×5 table, with **Cramér's V**.
- Difference in the share of 1-2 star reviews, with a **Newcombe** (score) CI.

## H2: Delivery duration vs review score
- Spearman ρ with a Fisher-z CI using the Bonett-Wright standard error.
- **Ordinal (proportional-odds) logistic regression** of review score on delivery days, controlling for log order value,
  freight share, multi-item and multi-seller flags, log seller volume, customer and seller region, and category group. Reported as the odds ratio per day and per week.
- OLS with **HC3** robust errors as a sensitivity check (adjusted and unadjusted).
- "Lateness beyond duration": the late flag is added to the models. A large late coefficient alongside a much smaller
  per-day coefficient shows that customers react to the **broken promise**, not only to slow delivery.

## H3: Repeat vs one-time customers
Fixed-window design to avoid time-at-risk bias: customers whose first purchase was in 2017-01 … 2018-02, with
repeat defined as a second valid purchase 1-180 days later. Every customer therefore has the full 180-day window.
First-order characteristics compared: review score, order value, delivery days (Mann-Whitney + Cliff's delta with
bootstrap CI), and late flag (two-proportion test + Newcombe CI). Holm correction across the four tests. A
multivariable logit is included as a sensitivity check.

## Experiment sizing (hypothetical)
`analytics/power.py` uses `NormalIndPower` with Cohen's h for a two-arm retention test from the observed 180-day
repeat rate. This is **not** an analysis of an experiment in the data (there is none). It shows the sample needed to
test a retention campaign properly, and an interactive version is on the dashboard.
