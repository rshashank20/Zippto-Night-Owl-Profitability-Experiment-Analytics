"""Bonus 1: daytime customer behaviour of night users vs day-only users.

Cohorts are defined by post-launch behaviour (night_user = at least one
delivered night order 00:00-04:00 IST after the 2026-09-28 launch;
day_only = post-launch daytime orders but no night order; neither = no
post-launch delivered order). Because cohort membership is self-selected
-- customers chose to order at night -- every cohort contrast here is
descriptive, not causal: night users may simply be different people, and
the pre-launch baseline shows whether they already were. The pre/post
change and diff-in-diff are reported as descriptive decompositions, not
as identified treatment effects (selection on post-launch behaviour and
differential trends are not removed by differencing).

The causal evidence on daytime spillover comes from the randomised
free-delivery experiment (reports/experiment_results.json, read at
runtime, never hardcoded here): treatment vs control daytime outcomes per
assigned customer. That experiment identifies the effect of waiving the
night fee, not the effect of launching night service, which both arms
received -- so it cannot by itself prove or rule out launch-level
cannibalisation of daytime orders.

Windows: pre = 2026-08-03..2026-09-27 and post = 2026-09-28..2026-11-22,
56 days (8 weeks) each, verified against the delivered data range.
Daytime = not night (04:00-24:00 IST). Contribution is the
order_contribution view from sql/01_analytical_views.sql; cohort
aggregates come from sql/05_customer_behaviour.sql. Denominators are
cohort customers (zero-order customers in a period stay in), except AOV
and contribution per order, which are ratios of totals.

Uncertainty: customer-level bootstrap (resample whole customers within
each cohort, the same resampled customers pre and post so change and
diff-in-diff keep the within-customer pairing), percentile 95% CIs.
These CIs quantify sampling variation only; they do nothing about
selection bias, which is the dominant threat to a causal reading.

Run from the repo root:  python src/customer_behaviour.py
Writes reports/customer_behaviour_results.json and the compact
dashboard/data/customer_behaviour.json extract. No analytical result is
hardcoded; every number is computed from sql/01 + sql/05 views and the
experiment results file.
"""
from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SEED = 42
N_BOOT = 5000
LAUNCH = date(2026, 9, 28)
PRE_START, PRE_END = LAUNCH - timedelta(days=56), LAUNCH - timedelta(days=1)
POST_START, POST_END = LAUNCH, LAUNCH + timedelta(days=55)
COHORTS = ("night_user", "day_only", "neither")
METRICS = ("day_orders_per_customer", "day_gmv_per_customer", "aov",
           "day_contribution_per_customer", "day_contribution_per_order",
           "repeat_rate", "active_day_share")


# ---------------------------------------------------------------- loading
def load_frames() -> dict:
    """Customer-level cohort frame + weekly panel + reconciliation counts."""
    con = duckdb.connect()
    con.execute(f"SET file_search_path='{ROOT}'")
    for sql in ("sql/01_analytical_views.sql",
                "sql/05_customer_behaviour.sql"):
        con.execute((ROOT / sql).read_text())
    cust = con.execute("SELECT * FROM cb_customer_daytime").df()
    weekly = con.execute("SELECT * FROM cb_customer_week_daytime").df()
    recon = con.execute("""
        SELECT
          (SELECT COUNT(*) FROM order_contribution) AS delivered_orders,
          (SELECT MIN(order_date) FROM order_contribution) AS first_date,
          (SELECT MAX(order_date) FROM order_contribution) AS last_date,
          (SELECT COUNT(*) FROM order_contribution
            WHERE order_date < DATE '2026-08-03'
               OR order_date > DATE '2026-11-22') AS outside_windows,
          (SELECT COUNT(*) FROM order_contribution
            WHERE order_date < DATE '2026-09-28' AND is_night)
              AS pre_launch_night_orders,
          (SELECT COUNT(DISTINCT order_date) FROM order_contribution
            WHERE order_date BETWEEN DATE '2026-08-03'
                                 AND DATE '2026-09-27') AS pre_days,
          (SELECT COUNT(DISTINCT order_date) FROM order_contribution
            WHERE order_date BETWEEN DATE '2026-09-28'
                                 AND DATE '2026-11-22') AS post_days
    """).df().iloc[0].to_dict()
    con.close()
    return {"customers": cust, "weekly": weekly, "reconciliation": recon}


def load_experiment() -> dict:
    return json.loads((ROOT / "reports/experiment_results.json").read_text())


# ------------------------------------------------------------- bootstrap
def _customer_matrix(cust: pd.DataFrame, weekly: pd.DataFrame,
                     cohort: str) -> np.ndarray:
    """One row per cohort customer; columns are resamplable sums.

    Pre and post columns sit side by side so a bootstrap draw resamples
    the same customers in both periods (paired change / diff-in-diff).
    The last 8 columns are post-launch weekly daytime order counts.
    """
    sub = cust[cust.cohort == cohort].reset_index(drop=True)
    wk = (weekly[(weekly.cohort == cohort) & (weekly.period == "post")]
          .pivot(index="customer_id", columns="week_index",
                 values="day_orders")
          .reindex(sub.customer_id).fillna(0))
    cols = [
        sub.pre_day_orders, sub.pre_day_gmv, sub.pre_day_contribution,
        (sub.pre_day_orders >= 2).astype(float),
        (sub.pre_day_orders > 0).astype(float),
        sub.post_day_orders, sub.post_day_gmv, sub.post_day_contribution,
        (sub.post_day_orders >= 2).astype(float),
        (sub.post_day_orders > 0).astype(float),
    ] + [wk[w] for w in range(1, 9)]
    return np.column_stack([np.asarray(c, float) for c in cols])


def _bootstrap_sums(data: np.ndarray, n_boot: int,
                    rng: np.random.Generator) -> np.ndarray:
    """Column sums over customer-level resamples (with replacement)."""
    n = len(data)
    out = np.empty((n_boot, data.shape[1]))
    for i in range(n_boot):
        idx = rng.integers(0, n, n)
        out[i] = np.bincount(idx, minlength=n) @ data
    return out


def _metrics_from_sums(sums: np.ndarray, n: int, period: str):
    """Metric values (scalar or bootstrap array) from column sums."""
    base = 0 if period == "pre" else 5
    orders = sums[..., base]
    gmv = sums[..., base + 1]
    contrib = sums[..., base + 2]
    with np.errstate(divide="ignore", invalid="ignore"):
        aov = np.where(orders > 0, gmv / np.where(orders > 0, orders, 1),
                       np.nan)
        cpo = np.where(orders > 0,
                       contrib / np.where(orders > 0, orders, 1), np.nan)
    return {
        "day_orders_per_customer": orders / n,
        "day_gmv_per_customer": gmv / n,
        "aov": aov,
        "day_contribution_per_customer": contrib / n,
        "day_contribution_per_order": cpo,
        "repeat_rate": sums[..., base + 3] / n,
        "active_day_share": sums[..., base + 4] / n,
    }


def _summarise_diff(point: float, boot: np.ndarray) -> dict:
    boot = np.asarray(boot, float)
    boot = boot[np.isfinite(boot)]
    return {
        "diff": float(point),
        "ci_low": float(np.percentile(boot, 2.5)),
        "ci_high": float(np.percentile(boot, 97.5)),
        "bootstrap_se": float(boot.std(ddof=1)),
    }


# ---------------------------------------------------------------- results
def _period_metrics(sub: pd.DataFrame, period: str) -> dict:
    orders = sub[f"{period}_day_orders"]
    gmv = sub[f"{period}_day_gmv"]
    contrib = sub[f"{period}_day_contribution"]
    n = len(sub)
    return {
        "customers": int(n),
        "day_orders": int(orders.sum()),
        "day_orders_per_customer": float(orders.mean()),
        "day_gmv": float(gmv.sum()),
        "day_gmv_per_customer": float(gmv.mean()),
        "aov": float(gmv.sum() / orders.sum()) if orders.sum() else None,
        "day_contribution": float(contrib.sum()),
        "day_contribution_per_customer": float(contrib.mean()),
        "day_contribution_per_order": (
            float(contrib.sum() / orders.sum()) if orders.sum() else None),
        "active_day_customers": int((orders > 0).sum()),
        "active_day_share": float((orders > 0).mean()),
        "repeat_customers": int((orders >= 2).sum()),
        "repeat_rate": float((orders >= 2).mean()),
    }


def compute_results(cust: pd.DataFrame, weekly: pd.DataFrame,
                    experiment: dict, reconciliation: dict | None = None,
                    n_boot: int = N_BOOT, seed: int = SEED) -> dict:
    assigned = len(cust)
    cohorts, metrics = {}, {"pre": {}, "post": {}}
    for cohort in COHORTS:
        sub = cust[cust.cohort == cohort]
        cohorts[cohort] = {
            "customers": int(len(sub)),
            "share_of_assigned": float(len(sub) / assigned),
            "post_night_orders": int(sub.post_night_orders.sum()),
            "night_orders_per_customer": float(sub.post_night_orders.mean()),
            "post_night_gmv_per_customer": float(sub.post_night_gmv.mean()),
            "post_night_contribution_per_customer": float(
                sub.post_night_contribution.mean()),
            "with_post_day_order": int((sub.post_day_orders > 0).sum()),
            "with_post_day_order_share": float((sub.post_day_orders > 0).mean()),
            "by_experiment_group": {
                str(g): int(k) for g, k in
                sub.experiment_group.value_counts().sort_index().items()},
        }
        for period in ("pre", "post"):
            metrics[period][cohort] = _period_metrics(sub, period)

    # --- bootstrap: night_user vs day_only, paired pre/post per customer
    rng = np.random.default_rng(seed)
    boot, point = {}, {}
    for cohort in ("night_user", "day_only"):
        data = _customer_matrix(cust, weekly, cohort)
        sums = _bootstrap_sums(data, n_boot, rng)
        n = len(data)
        boot[cohort] = {p: _metrics_from_sums(sums, n, p)
                        for p in ("pre", "post")}
        boot[cohort]["weekly_orders_per_customer"] = sums[:, 10:18] / n
        point[cohort] = {p: _metrics_from_sums(data.sum(axis=0), n, p)
                         for p in ("pre", "post")}

    comparisons: dict = {"pre_diff_night_minus_day_only": {},
                         "post_diff_night_minus_day_only": {},
                         "change_post_minus_pre": {"night_user": {},
                                                   "day_only": {}},
                         "diff_in_diff": {}}
    for metric in METRICS:
        for period in ("pre", "post"):
            d_point = float(point["night_user"][period][metric]
                            - point["day_only"][period][metric])
            d_boot = (boot["night_user"][period][metric]
                      - boot["day_only"][period][metric])
            entry = _summarise_diff(d_point, d_boot)
            base = float(point["day_only"][period][metric])
            entry["relative_to_day_only"] = (
                d_point / base if base else None)
            comparisons[f"{period}_diff_night_minus_day_only"][metric] = entry
        changes = {}
        for cohort in ("night_user", "day_only"):
            c_point = float(point[cohort]["post"][metric]
                            - point[cohort]["pre"][metric])
            c_boot = boot[cohort]["post"][metric] - boot[cohort]["pre"][metric]
            comparisons["change_post_minus_pre"][cohort][metric] = \
                _summarise_diff(c_point, c_boot)
            changes[cohort] = (c_point, c_boot)
        comparisons["diff_in_diff"][metric] = _summarise_diff(
            changes["night_user"][0] - changes["day_only"][0],
            changes["night_user"][1] - changes["day_only"][1])

    # --- weekly trends (day orders per cohort customer, all cohorts)
    weekly_out = {"pre": [], "post": []}
    for period in ("pre", "post"):
        for week in range(1, 9):
            start = (PRE_START if period == "pre" else POST_START) \
                + timedelta(days=7 * (week - 1))
            row = {"week": week, "week_start": start.isoformat(),
                   "week_end": (start + timedelta(days=6)).isoformat(),
                   "cohorts": {}}
            for cohort in COHORTS:
                w = weekly[(weekly.period == period)
                           & (weekly.week_index == week)
                           & (weekly.cohort == cohort)]
                n = cohorts[cohort]["customers"]
                row["cohorts"][cohort] = {
                    "customers": n,
                    "day_orders": int(w.day_orders.sum()),
                    "day_orders_per_cohort_customer": float(
                        w.day_orders.sum() / n),
                    "day_gmv_per_cohort_customer": float(w.day_gmv.sum() / n),
                    "day_contribution_per_cohort_customer": float(
                        w.day_contribution.sum() / n),
                    "active_day_share": float((w.day_orders > 0).mean())
                    if len(w) else None,
                }
            if period == "post":
                d_point = (row["cohorts"]["night_user"]
                           ["day_orders_per_cohort_customer"]
                           - row["cohorts"]["day_only"]
                           ["day_orders_per_cohort_customer"])
                d_boot = (boot["night_user"]["weekly_orders_per_customer"]
                          [:, week - 1]
                          - boot["day_only"]["weekly_orders_per_customer"]
                          [:, week - 1])
                row["diff_night_minus_day_only_day_orders_per_customer"] = \
                    _summarise_diff(d_point, d_boot)
            weekly_out[period].append(row)

    # --- randomised experiment spillover (read from file, not hardcoded)
    em = experiment["metrics"]
    spill_keys = ("day_orders_per_assigned", "day_contribution_per_assigned",
                  "night_var_contribution_per_assigned",
                  "total_var_contribution_per_assigned")
    spill = {}
    for key in spill_keys:
        m = em[key]
        spill[key] = {f: m.get(f) for f in
                      ("treatment", "control", "diff", "ci_low", "ci_high",
                       "p_value", "p_value_holm", "relative_lift",
                       "significant_05", "significant_05_holm")
                      if f in m}
    group_totals = experiment.get("group_totals", [])
    exp_day_orders = sum(g["day_orders"] for g in group_totals)
    exp_day_contrib = sum(g["day_contribution"] for g in group_totals)
    our_day_orders = int(cust.post_day_orders.sum())
    our_day_contrib = float(cust.post_day_contribution.sum())
    decomposition = (
        spill["night_var_contribution_per_assigned"]["diff"]
        + spill["day_contribution_per_assigned"]["diff"])
    spill["decomposition_check"] = {
        "night_var_diff_plus_day_diff": float(decomposition),
        "combined_var_diff": spill["total_var_contribution_per_assigned"]["diff"],
        "abs_difference": float(abs(
            decomposition
            - spill["total_var_contribution_per_assigned"]["diff"])),
    }
    spill["reconciliation_with_cohort_totals"] = {
        "post_day_orders_cohorts": our_day_orders,
        "post_day_orders_experiment_groups": float(exp_day_orders),
        "post_day_contribution_cohorts": our_day_contrib,
        "post_day_contribution_experiment_groups": float(exp_day_contrib),
        "day_contribution_abs_difference": float(
            abs(our_day_contrib - exp_day_contrib)),
    }
    spill["interpretation"] = (
        "Randomised intention-to-treat contrasts (free night delivery vs "
        "paid night fee) per assigned customer: these are causal for the "
        "fee waiver, on a different denominator from the cohort means "
        "above, and both arms had night service, so they do not identify "
        "the effect of launching night service itself. A daytime "
        "difference whose CI includes zero is positive-but-uncertain or "
        "negative-but-uncertain evidence, not proof of no spillover; and "
        "the combined day+night variable contribution already nets any "
        "daytime offset against the night variable loss, so the daytime "
        "term must not be added to it a second time.")

    # Sensitivity: intensity among customers active in the daytime in
    # that period. Day-only post active share is 100% by construction
    # (the cohort is defined by a post daytime order) while night users
    # can have zero post daytime orders, so the headline post gap mixes
    # this mechanical extensive margin with intensity. Conditioning on
    # activity is itself post-treatment selection -- descriptive only.
    sensitivity = {}
    for period in ("pre", "post"):
        sensitivity[period] = {}
        for cohort in ("night_user", "day_only"):
            sub = cust[(cust.cohort == cohort)
                       & (cust[f"{period}_day_orders"] > 0)]
            m = _period_metrics(sub, period)
            sensitivity[period][cohort] = {
                "active_day_customers": int(len(sub)),
                "day_orders_per_active_customer":
                    m["day_orders_per_customer"],
                "day_gmv_per_active_customer": m["day_gmv_per_customer"],
                "aov": m["aov"],
                "day_contribution_per_active_customer":
                    m["day_contribution_per_customer"],
                "repeat_rate_among_active": m["repeat_rate"],
            }
        sensitivity[period]["diff_night_minus_day_only"] = {
            k: (sensitivity[period]["night_user"][k]
                - sensitivity[period]["day_only"][k])
            for k in sensitivity[period]["night_user"]
            if k != "active_day_customers"}

    recon = dict(reconciliation or {})
    recon_out = {
        "delivered_orders": (int(recon["delivered_orders"])
                             if "delivered_orders" in recon else None),
        "first_delivered_date": str(recon.get("first_date"))[:10]
        if recon.get("first_date") is not None else None,
        "last_delivered_date": str(recon.get("last_date"))[:10]
        if recon.get("last_date") is not None else None,
        "delivered_outside_windows": (int(recon["outside_windows"])
                                      if "outside_windows" in recon else None),
        "pre_launch_night_orders": (int(recon["pre_launch_night_orders"])
                                    if "pre_launch_night_orders" in recon
                                    else None),
        "pre_window_days_with_delivered_orders": (
            int(recon["pre_days"]) if "pre_days" in recon else None),
        "post_window_days_with_delivered_orders": (
            int(recon["post_days"]) if "post_days" in recon else None),
        "assigned_customers": int(assigned),
        "cohort_partition_sum": int(sum(cohorts[c]["customers"]
                                        for c in COHORTS)),
        "post_day_orders_total": our_day_orders,
        "post_night_orders_total": int(cust.post_night_orders.sum()),
    }

    post_d = comparisons["post_diff_night_minus_day_only"]
    pre_d = comparisons["pre_diff_night_minus_day_only"]
    did = comparisons["diff_in_diff"]
    bullets = [
        f"Night users are {cohorts['night_user']['customers']:,} of "
        f"{assigned:,} assigned customers "
        f"({cohorts['night_user']['share_of_assigned']:.1%}); day-only "
        f"{cohorts['day_only']['customers']:,}; neither (no post-launch "
        f"delivered order) {cohorts['neither']['customers']:,}.",
        f"Post-launch daytime orders per customer: night users "
        f"{metrics['post']['night_user']['day_orders_per_customer']:.3f} vs "
        f"day-only {metrics['post']['day_only']['day_orders_per_customer']:.3f} "
        f"(diff {post_d['day_orders_per_customer']['diff']:+.3f}, 95% CI "
        f"[{post_d['day_orders_per_customer']['ci_low']:+.3f}, "
        f"{post_d['day_orders_per_customer']['ci_high']:+.3f}]).",
        f"But night users already ordered less in the daytime before "
        f"launch (pre diff {pre_d['day_orders_per_customer']['diff']:+.3f} "
        f"orders/customer), so part of the post gap is pre-existing "
        f"selection, not behaviour change.",
        f"Descriptive diff-in-diff for daytime orders/customer is "
        f"{did['day_orders_per_customer']['diff']:+.3f} (95% CI "
        f"[{did['day_orders_per_customer']['ci_low']:+.3f}, "
        f"{did['day_orders_per_customer']['ci_high']:+.3f}]); daytime "
        f"contribution/customer diff-in-diff is Rs "
        f"{did['day_contribution_per_customer']['diff']:+.2f} (95% CI "
        f"[{did['day_contribution_per_customer']['ci_low']:+.2f}, "
        f"{did['day_contribution_per_customer']['ci_high']:+.2f}]). "
        f"Daytime AOV is essentially the same in both cohorts pre and "
        f"post, so the gaps are frequency, not basket size.",
        f"Intensity check: among customers with at least one post "
        f"daytime order, daytime orders per active customer are "
        f"{sensitivity['post']['night_user']['day_orders_per_active_customer']:.3f} "
        f"(night users) vs "
        f"{sensitivity['post']['day_only']['day_orders_per_active_customer']:.3f} "
        f"(day-only) -- the headline post gap is the extensive margin "
        f"({1 - cohorts['night_user']['with_post_day_order_share']:.1%} of "
        f"night users have no post daytime order, while day-only "
        f"customers have one by definition), not lower intensity among "
        f"daytime-active customers. Night users' own daytime frequency "
        f"is essentially flat pre to post "
        f"({comparisons['change_post_minus_pre']['night_user']['day_orders_per_customer']['diff']:+.3f} "
        f"orders/customer); the day-only cohort's rise is expected from "
        f"conditioning on post-launch daytime activity.",
        "None of these cohort contrasts is causal: cohort membership is "
        "defined by post-launch night ordering, so selection bias (who "
        "chooses to order at night, lifecycle/tenure mix, regression to "
        "the mean) can produce a negative diff-in-diff with no "
        "cannibalisation at all. Read them as description of who night "
        "users are, and use the randomised experiment for the causal "
        "daytime-spillover question about the fee waiver.",
    ]

    return {
        "metadata": {
            "generated_by": "src/customer_behaviour.py "
                            "(sql/01 + sql/05 DuckDB views)",
            "question": "Do post-launch night users behave differently "
                        "in the daytime from day-only users?",
            "descriptive_not_causal": True,
            "definitions": {
                "night": "00:00 <= IST < 04:00",
                "daytime": "04:00 <= IST < 24:00 (not night)",
                "launch": LAUNCH.isoformat(),
                "pre_window": {"start": PRE_START.isoformat(),
                               "end": PRE_END.isoformat(),
                               "days": (PRE_END - PRE_START).days + 1},
                "post_window": {"start": POST_START.isoformat(),
                                "end": POST_END.isoformat(),
                                "days": (POST_END - POST_START).days + 1},
                "cohorts": {
                    "night_user": ">=1 delivered post-launch night order",
                    "day_only": ">=1 delivered post-launch daytime order "
                                "and no post-launch night order",
                    "neither": "no delivered post-launch order",
                },
                "denominator": "cohort customers, including zero-order "
                               "customers in the period (AOV and "
                               "contribution/order are ratios of totals)",
                "repeat": ">=2 daytime orders in the period",
                "contribution_formula": "0.22*(gmv-discount)+delivery_fee"
                                        "-rider_cost(hour)-7-allocated "
                                        "night store cost (Rs 2,300/"
                                        "store-night, post-launch night "
                                        "orders only; daytime orders "
                                        "carry none)",
            },
            "bootstrap": {
                "unit": "customer (resampled within cohort; same "
                        "customers pre and post)",
                "reps": int(n_boot),
                "seed": int(seed),
                "ci": "percentile 95%",
                "note": "CIs cover sampling variation only, not "
                        "selection bias.",
            },
            "caveats": [
                "Cohorts are self-selected by post-launch behaviour: "
                "descriptive contrasts, not causal effects of night "
                "ordering.",
                "Pre-launch baseline gaps show night users already "
                "differed before launch; diff-in-diff does not remove "
                "selection on post-launch behaviour or differential "
                "trends.",
                "The randomised experiment identifies free-vs-paid night "
                "delivery, not launching night service (both arms had "
                "it), and uses per-assigned denominators.",
                "Neither/inactive customers are reported for the "
                "partition but excluded from the night-vs-day-only "
                "contrasts.",
                "Day-only post daytime activity is 100% by construction "
                "while night users can have zero post daytime orders: "
                "headline post gaps mechanically favour day-only on "
                "the extensive margin (see "
                "sensitivity_conditional_on_day_activity).",
            ],
        },
        "reconciliation": recon_out,
        "cohorts": cohorts,
        "metrics": metrics,
        "comparisons": comparisons,
        "sensitivity_conditional_on_day_activity": sensitivity,
        "weekly_post": weekly_out["post"],
        "weekly_pre": weekly_out["pre"],
        "experiment_spillover": spill,
        "interpretation": {
            "headline_bullets": bullets,
            "selection_bias": (
                "Night users chose to order at night after launch. "
                "Anything that predicts that choice and also predicts "
                "daytime frequency (tenure, lifecycle stage, household "
                "routine, prior engagement) confounds the cohort "
                "contrast, and conditioning on post-launch behaviour "
                "can itself induce bias. The pre-launch gaps quantify "
                "part of this: the cohorts were not comparable at "
                "baseline."),
            "causal_boundary": (
                "Descriptive cohort gaps and diff-in-diff must not be "
                "quoted as cannibalisation caused by night ordering or "
                "by the launch. The causal daytime-spillover estimate "
                "for the fee waiver is the randomised experiment "
                "contrast in experiment_spillover; the launch effect "
                "itself is not identified by either analysis."),
        },
    }


def _round(obj, ndigits=6):
    if isinstance(obj, dict):
        return {k: _round(v, ndigits) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_round(v, ndigits) for v in obj]
    if isinstance(obj, float):
        return round(obj, ndigits)
    return obj


def dashboard_extract(results: dict) -> dict:
    """Compact extract for dashboard/chatbot reuse (rounded, no weekly_pre)."""
    keep_metrics = ("customers", "day_orders", "day_orders_per_customer",
                    "day_gmv_per_customer", "aov",
                    "day_contribution_per_customer",
                    "day_contribution_per_order", "active_day_share",
                    "repeat_rate")
    extract = {
        "_provenance": "Generated by src/customer_behaviour.py from "
                       "reports/customer_behaviour_results.json inputs "
                       "(sql/01 + sql/05 views; experiment spillover read "
                       "from reports/experiment_results.json). Descriptive "
                       "cohort contrasts, not causal. Do not edit by hand.",
        "definitions": results["metadata"]["definitions"],
        "bootstrap": results["metadata"]["bootstrap"],
        "caveats": results["metadata"]["caveats"],
        "cohorts": {c: {k: v for k, v in results["cohorts"][c].items()
                        if k != "by_experiment_group"}
                    for c in COHORTS},
        "metrics": {p: {c: {k: results["metrics"][p][c][k]
                            for k in keep_metrics}
                        for c in ("night_user", "day_only")}
                    for p in ("pre", "post")},
        "comparisons": results["comparisons"],
        "sensitivity_conditional_on_day_activity":
            results["sensitivity_conditional_on_day_activity"],
        "weekly_post": [
            {"week": w["week"], "week_start": w["week_start"],
             "night_user_day_orders_per_customer":
                 w["cohorts"]["night_user"]["day_orders_per_cohort_customer"],
             "day_only_day_orders_per_customer":
                 w["cohorts"]["day_only"]["day_orders_per_cohort_customer"],
             "diff_night_minus_day_only":
                 w["diff_night_minus_day_only_day_orders_per_customer"]}
            for w in results["weekly_post"]],
        "experiment_spillover": results["experiment_spillover"],
        "headline_bullets": results["interpretation"]["headline_bullets"],
    }
    return _round(extract)


def main() -> None:
    frames = load_frames()
    results = compute_results(frames["customers"], frames["weekly"],
                              load_experiment(), frames["reconciliation"])
    out = ROOT / "reports/customer_behaviour_results.json"
    out.write_text(json.dumps(results, indent=2) + "\n")
    dash = ROOT / "dashboard/data/customer_behaviour.json"
    dash.write_text(json.dumps(dashboard_extract(results), indent=2) + "\n")
    for bullet in results["interpretation"]["headline_bullets"]:
        print("-", bullet)
    print(f"wrote {out.relative_to(ROOT)} and {dash.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
