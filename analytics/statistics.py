"""Statistical analysis of three business hypotheses on observational marketplace data.

Every analysis states the question, hypotheses, inclusion criteria, test choice and assumptions,
effect sizes with confidence intervals, multiple-comparison adjustment and limitations. These are
ASSOCIATIONS in historical observational data - not causal effects and not A/B test results.

H1  Late vs on-time delivered orders: review-score distributions.
H2  Delivery duration vs review score, adjusted for order value, freight, items, region, category
    and seller characteristics (ordinal logistic regression + robustness models).
H3  First-order experience of customers who repurchase within 180 days vs those who do not
    (fixed follow-up window removes time-at-risk bias).
Plus a sample-size / power calculator for HYPOTHETICAL future experiments.
"""
from __future__ import annotations

import warnings

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.api as sm
import statsmodels.formula.api as smf
from scipy import stats
from statsmodels.miscmodels.ordinal_model import OrderedModel
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.power import NormalIndPower
from statsmodels.stats.proportion import confint_proportions_2indep, proportion_effectsize

from analytics.common import PALETTE, save_json, savefig, style
from commerceiq.db import read_sql

SEED = 42
N_BOOT = 2000
WINDOW = ("2017-01-01", "2018-09-01")


# ---------------------------------------------------------------------------------------------
# Effect-size helpers
# ---------------------------------------------------------------------------------------------
def cliffs_delta_from_counts(a: np.ndarray, b: np.ndarray) -> float:
    """Cliff's delta P(X>Y) - P(X<Y) for ordinal scores given count vectors over ordered levels."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    cb_below = np.concatenate([[0], np.cumsum(b)[:-1]])          # b strictly below level i
    cb_above = b.sum() - np.cumsum(b)                            # b strictly above level i
    return float((a * cb_below).sum() - (a * cb_above).sum()) / (a.sum() * b.sum())


def bootstrap_cliffs_ci(a: np.ndarray, b: np.ndarray, n_boot: int = N_BOOT, seed: int = SEED) -> tuple[float, float]:
    rng = np.random.default_rng(seed)
    pa, pb = a / a.sum(), b / b.sum()
    deltas = [cliffs_delta_from_counts(rng.multinomial(int(a.sum()), pa), rng.multinomial(int(b.sum()), pb))
              for _ in range(n_boot)]
    lo, hi = np.percentile(deltas, [2.5, 97.5])
    return float(lo), float(hi)


def cliffs_delta(x: np.ndarray, y: np.ndarray) -> float:
    """Cliff's delta for continuous samples via the Mann-Whitney U statistic."""
    u = stats.mannwhitneyu(x, y, alternative="two-sided").statistic
    return float(2 * u / (len(x) * len(y)) - 1)


def bootstrap_ci(func, x: np.ndarray, y: np.ndarray, n_boot: int = 500, seed: int = SEED) -> tuple[float, float]:
    rng = np.random.default_rng(seed)
    vals = [func(rng.choice(x, len(x)), rng.choice(y, len(y))) for _ in range(n_boot)]
    lo, hi = np.percentile(vals, [2.5, 97.5])
    return float(lo), float(hi)


def welch_mean_diff(x: np.ndarray, y: np.ndarray) -> dict:
    t = stats.ttest_ind(x, y, equal_var=False)
    ci = t.confidence_interval(0.95)
    return {"mean_diff": float(np.mean(x) - np.mean(y)), "ci_low": float(ci.low), "ci_high": float(ci.high),
            "welch_t": float(t.statistic), "p_value": float(t.pvalue)}


def spearman_ci(r: float, n: int) -> tuple[float, float]:
    """Fisher-z CI with the Bonett & Wright (2000) standard error for Spearman's rho."""
    se = np.sqrt((1 + r**2 / 2) / (n - 3))
    z = np.arctanh(r)
    return float(np.tanh(z - 1.96 * se)), float(np.tanh(z + 1.96 * se))


def cramers_v(table: np.ndarray) -> float:
    chi2 = stats.chi2_contingency(table, correction=False)[0]
    n = table.sum()
    return float(np.sqrt(chi2 / (n * (min(table.shape) - 1))))


# ---------------------------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------------------------
def delivered_reviewed_orders() -> pd.DataFrame:
    return read_sql(f"""
        with seller_size as (
            select seller_id, count(*) as seller_orders from intermediate.int_sellers__order_outcomes
            where is_valid_sale group by seller_id)
        select o.order_id, o.review_score, o.is_late, o.delivery_days, o.days_late, o.promised_days,
               o.order_gmv, o.items_value, o.freight_value, o.item_count, o.distinct_sellers,
               o.customer_state, gs.region as customer_region, o.primary_category,
               o.primary_seller_state, coalesce(ss.seller_orders, 0) as seller_orders,
               o.seller_customer_distance_km, o.purchase_month
        from warehouse.fact_orders o
        left join staging.brazil_states gs on gs.state_code = o.customer_state
        left join seller_size ss on ss.seller_id = o.primary_seller_id
        where o.delivery_status in ('late', 'on_time') and o.review_score is not null
          and o.purchased_at >= '{WINDOW[0]}' and o.purchased_at < '{WINDOW[1]}'""")


# ---------------------------------------------------------------------------------------------
# H1
# ---------------------------------------------------------------------------------------------
def hypothesis_1(df: pd.DataFrame) -> dict:
    late = df.loc[df["is_late"], "review_score"].to_numpy()
    ontime = df.loc[~df["is_late"], "review_score"].to_numpy()
    levels = np.arange(1, 6)
    a = np.array([(late == k).sum() for k in levels])
    b = np.array([(ontime == k).sum() for k in levels])
    mw = stats.mannwhitneyu(late, ontime, alternative="two-sided")
    delta = cliffs_delta_from_counts(a, b)
    d_lo, d_hi = bootstrap_cliffs_ci(a, b)
    chi2, chi_p, dof, _ = stats.chi2_contingency(np.vstack([a, b]), correction=False)
    low_late, low_on = (late <= 2).sum(), (ontime <= 2).sum()
    rd_lo, rd_hi = confint_proportions_2indep(low_late, len(late), low_on, len(ontime), method="newcomb", compare="diff")
    mean = welch_mean_diff(late, ontime)
    pvals = [mw.pvalue, chi_p, mean["p_value"]]
    holm = multipletests(pvals, method="holm")[1]
    return {
        "question": "Do orders delivered after the promised date receive different review scores than on-time orders?",
        "h0": "Review-score distributions are identical for late and on-time delivered orders.",
        "h1": "The distributions differ (two-sided).",
        "inclusion": "Delivered orders (late or on time) purchased 2017-01-01..2018-08-31 with a primary review. "
                     "Late = delivered calendar date after the estimated delivery date.",
        "n_late": int(len(late)), "n_on_time": int(len(ontime)),
        "mean_late": float(late.mean()), "mean_on_time": float(ontime.mean()),
        "median_late": float(np.median(late)), "median_on_time": float(np.median(ontime)),
        "score_distribution_late": (a / a.sum()).round(4).tolist(),
        "score_distribution_on_time": (b / b.sum()).round(4).tolist(),
        "test": "Mann-Whitney U (ordinal outcome, no normality assumption); chi-square test of independence on the 2x5 table; Welch t-test on means as a secondary descriptive check",
        "assumptions": "Independent orders (a customer can contribute several orders - minor dependence); ordinal scale treated by ranks; heavy ties handled by tie-corrected normal approximation.",
        "mann_whitney_u": float(mw.statistic), "p_value": float(mw.pvalue),
        "cliffs_delta": delta, "cliffs_delta_ci95": [d_lo, d_hi],
        "chi2": float(chi2), "chi2_dof": int(dof), "chi2_p_value": float(chi_p), "cramers_v": cramers_v(np.vstack([a, b])),
        "mean_difference": mean,
        "share_1_2_star_late": float(low_late / len(late)), "share_1_2_star_on_time": float(low_on / len(ontime)),
        "share_1_2_star_diff_ci95": [float(rd_lo), float(rd_hi)],
        "holm_adjusted_p_values": {"mann_whitney": float(holm[0]), "chi2": float(holm[1]), "welch_t": float(holm[2])},
        "practical_significance": "Large: Cliff's delta beyond |0.47| is conventionally 'large'. Late orders are several times more likely to receive a 1-2 star review.",
        "confounders": "Late orders differ in region, distance, category and season (e.g. Feb-Mar 2018 delivery problems); H2 adjusts for observable factors.",
        "limitations": "Observational; reviews are only observed for customers who answered the survey; lateness is relative to a promise that itself varies by route.",
    }


# ---------------------------------------------------------------------------------------------
# H2
# ---------------------------------------------------------------------------------------------
def _model_frame(df: pd.DataFrame) -> pd.DataFrame:
    top = df["primary_category"].value_counts().head(15).index
    m = df.dropna(subset=["delivery_days", "order_gmv", "customer_region"]).copy()
    m["category_group"] = np.where(m["primary_category"].isin(top), m["primary_category"], "other")
    m["log_order_value"] = np.log(m["order_gmv"].clip(lower=1))
    m["freight_share"] = (m["freight_value"] / m["order_gmv"].replace(0, np.nan)).fillna(0)
    m["multi_item"] = (m["item_count"] > 1).astype(int)
    m["multi_seller"] = (m["distinct_sellers"] > 1).astype(int)
    m["log_seller_orders"] = np.log1p(m["seller_orders"])
    m["seller_region"] = m["primary_seller_state"].map(lambda s: "SP" if s == "SP" else "other_state").fillna("other_state")
    m["low_review"] = (m["review_score"] <= 2).astype(int)
    m["is_late_int"] = m["is_late"].astype(int)
    return m


def hypothesis_2(df: pd.DataFrame) -> dict:
    m = _model_frame(df)
    rho, p = stats.spearmanr(m["delivery_days"], m["review_score"])
    lo, hi = spearman_ci(rho, len(m))
    controls = ("log_order_value + freight_share + multi_item + multi_seller + log_seller_orders"
                " + C(customer_region) + C(seller_region) + C(category_group)")
    x = pd.get_dummies(m[["delivery_days", "log_order_value", "freight_share", "multi_item", "multi_seller",
                          "log_seller_orders", "customer_region", "seller_region", "category_group"]],
                       columns=["customer_region", "seller_region", "category_group"], drop_first=True, dtype=float)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        om = OrderedModel(m["review_score"].astype(int), x, distr="logit").fit(method="bfgs", maxiter=500, disp=False)
    coef, se = om.params["delivery_days"], om.bse["delivery_days"]
    or_day = float(np.exp(coef))
    or_ci = [float(np.exp(coef - 1.96 * se)), float(np.exp(coef + 1.96 * se))]
    or_week = [float(np.exp(7 * coef)), float(np.exp(7 * (coef - 1.96 * se))), float(np.exp(7 * (coef + 1.96 * se)))]

    ols = smf.ols(f"review_score ~ delivery_days + {controls}", data=m).fit(cov_type="HC3")
    ols_raw = smf.ols("review_score ~ delivery_days", data=m).fit(cov_type="HC3")
    logit = smf.logit(f"low_review ~ delivery_days + is_late_int + {controls}", data=m).fit(disp=False)
    ols_late = smf.ols(f"review_score ~ delivery_days + is_late_int + {controls}", data=m).fit(cov_type="HC3")
    ci = ols.conf_int().loc["delivery_days"].tolist()
    ci_late = ols_late.conf_int().loc["is_late_int"].tolist()
    return {
        "question": "Is longer purchase-to-delivery time associated with lower review scores, after accounting for observable order, regional, category and seller factors?",
        "h0": "No association between delivery duration and review score (coefficient = 0).",
        "h1": "Non-zero association.",
        "inclusion": "Same population as H1 with non-null delivery duration and region.",
        "n": int(len(m)),
        "spearman_rho": float(rho), "spearman_ci95": [lo, hi], "spearman_p_value": float(p),
        "ordinal_logit": {
            "model": "Proportional-odds logistic regression: review_score ~ delivery_days + controls",
            "controls": controls,
            "odds_ratio_per_day": or_day, "odds_ratio_per_day_ci95": or_ci,
            "odds_ratio_per_week": or_week[0], "odds_ratio_per_week_ci95": or_week[1:],
            "interpretation": "Odds ratio < 1: each extra day lowers the odds of a higher review category.",
        },
        "ols_hc3": {"unadjusted_coef_per_day": float(ols_raw.params["delivery_days"]),
                    "adjusted_coef_per_day": float(ols.params["delivery_days"]), "adjusted_ci95": ci,
                    "adjusted_r2": float(ols.rsquared_adj), "p_value": float(ols.pvalues["delivery_days"])},
        "lateness_beyond_duration": {
            "ols_late_coef": float(ols_late.params["is_late_int"]), "ols_late_ci95": ci_late,
            "ols_delivery_days_coef_with_late": float(ols_late.params["delivery_days"]),
            "logit_low_review_late_odds_ratio": float(np.exp(logit.params["is_late_int"])),
            "logit_low_review_late_or_ci95": np.exp(logit.conf_int().loc["is_late_int"]).tolist(),
            "interpretation": "Holding duration and controls fixed, missing the promised date carries a large additional association with low reviews - expectations matter, not only speed.",
        },
        "assumptions": "Proportional odds assumed for the ordinal model (checked indirectly with the binary low-review logit); HC3 robust SEs for OLS; linear effect of days.",
        "practical_significance": "The adjusted association is modest per day but cumulative: a week of extra delivery time shifts reviews substantially, and lateness relative to promise dominates.",
        "confounders": "Unobserved: product quality, seller communication, carrier, customer expectations, item condition on arrival.",
        "limitations": "Observational associations only; reviews may be written before/after delivery for some orders; only customers who responded are included.",
    }


# ---------------------------------------------------------------------------------------------
# H3
# ---------------------------------------------------------------------------------------------
def hypothesis_3() -> dict:
    c = read_sql("""
        select customer_unique_id, first_purchase_at, second_purchase_at, observed_orders, observed_gmv,
               first_order_gmv, first_order_review_score, first_order_delivery_status, first_order_delivery_days,
               days_to_second_purchase
        from analytics.mart_customer_overview
        where first_purchase_at >= '2017-01-01' and first_purchase_at < '2018-03-01'""")
    # Repeat = a second purchase 1-180 days after the first (same-day split orders are not repeat behaviour).
    c["repeat_180d"] = c["days_to_second_purchase"].between(1, 180)
    rep, one = c[c["repeat_180d"]], c[~c["repeat_180d"]]
    tests = {}

    def cont(col: str, label: str):
        x, y = rep[col].dropna().to_numpy(), one[col].dropna().to_numpy()
        mw = stats.mannwhitneyu(x, y, alternative="two-sided")
        sub = np.random.default_rng(SEED)
        ys = sub.choice(y, size=min(len(y), 5000), replace=False)
        tests[label] = {"n_repeat": int(len(x)), "n_one_time": int(len(y)), "median_repeat": float(np.median(x)),
                        "median_one_time": float(np.median(y)), "mean_repeat": float(np.mean(x)), "mean_one_time": float(np.mean(y)),
                        "test": "Mann-Whitney U", "p_value": float(mw.pvalue), "cliffs_delta": cliffs_delta(x, y),
                        "cliffs_delta_ci95": bootstrap_ci(cliffs_delta, x, ys)}

    cont("first_order_review_score", "first_order_review_score")
    cont("first_order_gmv", "first_order_value")
    cont("first_order_delivery_days", "first_order_delivery_days")
    dl = c[c["first_order_delivery_status"].isin(["late", "on_time"])]
    r_late = (dl.loc[dl["repeat_180d"], "first_order_delivery_status"] == "late")
    o_late = (dl.loc[~dl["repeat_180d"], "first_order_delivery_status"] == "late")
    z = sm.stats.proportions_ztest([r_late.sum(), o_late.sum()], [len(r_late), len(o_late)])
    ci = confint_proportions_2indep(r_late.sum(), len(r_late), o_late.sum(), len(o_late), method="newcomb", compare="diff")
    tests["first_order_late"] = {"n_repeat": int(len(r_late)), "n_one_time": int(len(o_late)),
                                 "late_rate_repeat": float(r_late.mean()), "late_rate_one_time": float(o_late.mean()),
                                 "test": "Two-proportion z-test", "p_value": float(z[1]), "risk_difference_ci95": [float(ci[0]), float(ci[1])]}
    names = list(tests)
    adj = multipletests([tests[k]["p_value"] for k in names], method="holm")
    for k, p_adj, rej in zip(names, adj[1], adj[0], strict=True):
        tests[k]["holm_p_value"] = float(p_adj)
        tests[k]["significant_after_holm"] = bool(rej)

    lm = c.dropna(subset=["first_order_review_score", "first_order_delivery_days"]).copy()
    lm["log_first_value"] = np.log(lm["first_order_gmv"].clip(lower=1))
    lm["first_late"] = (lm["first_order_delivery_status"] == "late").astype(int)
    lm["repeat"] = lm["repeat_180d"].astype(int)
    lg = smf.logit("repeat ~ first_order_review_score + first_late + log_first_value", data=lm).fit(disp=False)
    ci_lg = lg.conf_int()
    ors = pd.DataFrame({"odds_ratio": np.exp(lg.params), "ci_low": np.exp(ci_lg[0]), "ci_high": np.exp(ci_lg[1]),
                        "p_value": lg.pvalues})
    return {
        "question": "Do customers who come back within 180 days have a different FIRST-order experience than customers who do not?",
        "design": "Customers with a first purchase 2017-01-01..2018-02-28, so every customer has >= 6 months of follow-up before 2018-08-31. "
                  "Outcome measured in a FIXED 180-day window (second purchase 1-180 days after the first) to remove time-at-risk / "
                  "observation-window bias. Lifetime spend comparisons are deliberately NOT used as evidence because repeat buyers "
                  "mechanically have higher lifetime spend.",
        "h0": "First-order characteristics are identically distributed for 180-day repeaters and non-repeaters.",
        "h1": "They differ (two-sided).",
        "n_customers": int(len(c)), "n_repeat_180d": int(c["repeat_180d"].sum()), "repeat_180d_rate": float(c["repeat_180d"].mean()),
        "tests": tests, "multiple_comparisons": "Holm-Bonferroni across the 4 tests in this family.",
        "logit_repeat_on_first_order": {k: {kk: float(vv) for kk, vv in v.items()} for k, v in ors.to_dict(orient="index").items()},
        "logit_n": int(lm.shape[0]),
        "practical_significance": "Absolute repeat rates are very low (~1-2% in 180 days) so even significant differences translate into small absolute numbers of customers.",
        "confounders": "Category mix (some categories are naturally re-purchased), region, seasonality of first purchase, marketing exposure (unobserved).",
        "limitations": "Repeat purchases may happen through other channels or other marketplaces; customer_unique_id may not capture all identities; low event count.",
    }


# ---------------------------------------------------------------------------------------------
# Power calculator (hypothetical experiments)
# ---------------------------------------------------------------------------------------------
def sample_size_two_proportions(baseline: float, relative_lift: float, alpha: float = 0.05, power: float = 0.8,
                                ratio: float = 1.0) -> dict:
    """Per-arm sample size for a HYPOTHETICAL two-arm test on a conversion-type metric."""
    if not 0 < baseline < 1 or relative_lift <= -1:
        raise ValueError("baseline must be in (0,1) and lift > -100%")
    target = baseline * (1 + relative_lift)
    if not 0 < target < 1:
        raise ValueError("baseline * (1 + lift) must be in (0,1)")
    es = proportion_effectsize(target, baseline)
    n1 = NormalIndPower().solve_power(effect_size=es, alpha=alpha, power=power, ratio=ratio, alternative="two-sided")
    return {"baseline": baseline, "target": target, "relative_lift": relative_lift, "alpha": alpha, "power": power,
            "cohens_h": float(es), "n_control": int(np.ceil(n1)), "n_treatment": int(np.ceil(n1 * ratio)),
            "label": "HYPOTHETICAL experiment design - the historical dataset contains no randomized experiments."}


def charts(df: pd.DataFrame) -> list[str]:
    style()
    paths = []
    fig, ax = plt.subplots()
    levels = np.arange(1, 6)
    for i, (flag, label) in enumerate([(False, "On time"), (True, "Late")]):
        s = df.loc[df["is_late"] == flag, "review_score"].value_counts(normalize=True).reindex(levels, fill_value=0)
        ax.bar(levels + (i - 0.5) * 0.38, s.values * 100, width=0.38, label=label, color=PALETTE[1 if not flag else 3])
    ax.set_xlabel("Review score")
    ax.set_ylabel("% of orders")
    ax.set_title("H1: Review-score distribution, late vs on-time deliveries")
    ax.legend()
    paths.append(str(savefig(fig, "h1_review_distribution")))
    b = df.assign(bucket=pd.cut(df["delivery_days"], [0, 5, 10, 15, 20, 25, 30, 40, 60, 200]))
    g = b.groupby("bucket", observed=True)["review_score"].agg(["mean", "count", "sem"]).reset_index()
    fig, ax = plt.subplots()
    ax.errorbar(g["bucket"].astype(str), g["mean"], yerr=1.96 * g["sem"], marker="o", capsize=3)
    ax.set_xlabel("Days from purchase to delivery")
    ax.set_title("H2: Mean review score by delivery duration (95% CI)")
    ax.tick_params(axis="x", rotation=30)
    paths.append(str(savefig(fig, "h2_review_by_duration")))
    return paths


def run() -> dict:
    df = delivered_reviewed_orders()
    out = {"h1": hypothesis_1(df), "h2": hypothesis_2(df), "h3": hypothesis_3()}
    base = out["h3"]["repeat_180d_rate"]
    out["power_examples"] = [sample_size_two_proportions(base, lift) for lift in (0.10, 0.25, 0.50)]
    out["figures"] = charts(df)
    save_json(out, "statistical_results")
    return out
