"""Module 4: free night-delivery experiment analysis.

Intention-to-treat over all assigned customers (zero-order customers
included). The customer is the unit of randomisation and inference:
continuous outcomes use Welch's t-test on customer-level aggregates,
conversion uses a two-proportion z-test, and ratio metrics (AOV,
margin per order, conditional frequency) use a customer-level bootstrap
that resamples whole customers within each group, retaining all of a
customer's orders together.

Selected primary outcome (chosen for this readout, not documented in advance): variable contribution per assigned
customer at night -- net revenue minus rider and packaging, excluding the
shared fixed night-store cost, which the waiver does not cause. All other
metrics are exploratory secondaries; Holm-adjusted p-values are reported
alongside raw p-values for the secondary family.

Run from the repo root:  python src/experiment_analysis.py
Writes reports/experiment_results.json, reports/experiment_analysis.md
and reports/figures/*.svg. No analytical result is hardcoded; every
number is computed from sql/01 + sql/04 views over the cleaned data.
"""
from __future__ import annotations

import json
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
SEED = 42
N_BOOT = 5000
ALPHA = 0.05
TREAT, CONTROL = "free_delivery", "control"
NIGHT_FEE_CONTROL = 25.0  # standard night delivery fee (cost/compliance check)


# ---------------------------------------------------------------- loading
def load_frames() -> dict[str, pd.DataFrame]:
    con = duckdb.connect()
    con.execute(f"SET file_search_path='{ROOT}'")
    for sql in ("sql/01_analytical_views.sql", "sql/04_experiment_analysis.sql"):
        con.execute((ROOT / sql).read_text())
    frames = {
        name: con.execute(f"SELECT * FROM {name}").df()
        for name in ("customer_experiment", "customer_week_experiment",
                     "fee_compliance", "experiment_group_totals")
    }
    frames["store_nights"] = con.execute(
        "SELECT SUM(store_night_cost) AS total_cost, "
        "SUM(unallocated_cost) AS unallocated, COUNT(*) AS store_nights "
        "FROM store_nights").df()
    return frames


# ------------------------------------------------------------ stat helpers
def welch(t: np.ndarray, c: np.ndarray) -> dict:
    """Welch two-sample t-test for mean(t) - mean(c) with 95% CI."""
    t, c = np.asarray(t, float), np.asarray(c, float)
    diff = t.mean() - c.mean()
    vt, vc = t.var(ddof=1) / len(t), c.var(ddof=1) / len(c)
    se = np.sqrt(vt + vc)
    df = (vt + vc) ** 2 / (vt ** 2 / (len(t) - 1) + vc ** 2 / (len(c) - 1))
    crit = stats.t.ppf(1 - ALPHA / 2, df)
    p = 2 * stats.t.sf(abs(diff / se), df) if se > 0 else 1.0
    return {"diff": float(diff), "se": float(se), "df": float(df),
            "ci_low": float(diff - crit * se), "ci_high": float(diff + crit * se),
            "p_value": float(p)}


def two_proportion(x_t: int, n_t: int, x_c: int, n_c: int) -> dict:
    """Two-proportion z-test (pooled SE for p, unpooled SE for the CI)."""
    p_t, p_c = x_t / n_t, x_c / n_c
    diff = p_t - p_c
    pooled = (x_t + x_c) / (n_t + n_c)
    se_pooled = np.sqrt(pooled * (1 - pooled) * (1 / n_t + 1 / n_c))
    se = np.sqrt(p_t * (1 - p_t) / n_t + p_c * (1 - p_c) / n_c)
    z = diff / se_pooled if se_pooled > 0 else 0.0
    crit = stats.norm.ppf(1 - ALPHA / 2)
    return {"diff": float(diff), "se": float(se),
            "ci_low": float(diff - crit * se), "ci_high": float(diff + crit * se),
            "p_value": float(2 * stats.norm.sf(abs(z)))}


def smd(t: np.ndarray, c: np.ndarray) -> float:
    """Standardised mean difference (pooled SD)."""
    t, c = np.asarray(t, float), np.asarray(c, float)
    pooled = np.sqrt((t.var(ddof=1) + c.var(ddof=1)) / 2)
    return float((t.mean() - c.mean()) / pooled) if pooled > 0 else 0.0


def bootstrap_ratio(num_t, den_t, num_c, den_c, n_boot=N_BOOT, seed=SEED):
    """Customer-level bootstrap for ratio(t) - ratio(c), e.g. AOV.

    Resamples customers within each group (all their orders move together)
    and recomputes sum(num)/sum(den) in every replicate. Batched matrix
    computation; percentile 95% CI; two-sided bootstrap p-value.
    """
    rng = np.random.default_rng(seed)
    arrays = [np.asarray(a, float) for a in (num_t, den_t, num_c, den_c)]
    point = arrays[0].sum() / arrays[1].sum() - arrays[2].sum() / arrays[3].sum()
    diffs = np.empty(n_boot)
    batch = 250
    for start in range(0, n_boot, batch):
        b = min(batch, n_boot - start)
        ratios = []
        for num, den in ((arrays[0], arrays[1]), (arrays[2], arrays[3])):
            idx = rng.integers(0, len(num), size=(b, len(num)))
            ratios.append(num[idx].sum(axis=1) / den[idx].sum(axis=1))
        diffs[start:start + b] = ratios[0] - ratios[1]
    lo, hi = np.percentile(diffs, [2.5, 97.5])
    p = 2 * min((diffs <= 0).mean(), (diffs >= 0).mean())
    return {"diff": float(point), "se": float(diffs.std(ddof=1)),
            "ci_low": float(lo), "ci_high": float(hi),
            "p_value": float(min(p, 1.0)), "n_boot": n_boot, "seed": seed}


def holm(pvals: dict[str, float]) -> dict[str, float]:
    """Holm step-down adjusted p-values."""
    items = sorted(pvals.items(), key=lambda kv: kv[1])
    m, adj, running = len(items), {}, 0.0
    for i, (k, p) in enumerate(items):
        running = max(running, (m - i) * p)
        adj[k] = float(min(running, 1.0))
    return adj


def ols_clustered(y, X, clusters):
    """OLS with cluster-robust (CR0 sandwich) standard errors."""
    y, X = np.asarray(y, float), np.asarray(X, float)
    XtX_inv = np.linalg.inv(X.T @ X)
    beta = XtX_inv @ X.T @ y
    resid = y - X @ beta
    meat = np.zeros((X.shape[1], X.shape[1]))
    df = pd.DataFrame({"g": clusters})
    for _, idx in df.groupby("g").groups.items():
        idx = np.asarray(list(idx))
        score = X[idx].T @ resid[idx]
        meat += np.outer(score, score)
    cov = XtX_inv @ meat @ XtX_inv
    se = np.sqrt(np.diag(cov))
    p = 2 * stats.norm.sf(np.abs(beta / se))
    return beta, se, p


# ---------------------------------------------------------------- analysis
def analyse(frames: dict[str, pd.DataFrame]) -> dict:
    cust = frames["customer_experiment"]
    t = cust[cust.experiment_group == TREAT]
    c = cust[cust.experiment_group == CONTROL]
    R: dict = {"design": {
        "assigned_total": int(len(cust)),
        "assigned_treatment": int(len(t)), "assigned_control": int(len(c)),
        "alpha": ALPHA, "bootstrap_reps": N_BOOT, "bootstrap_seed": SEED,
        "primary_outcome": "night variable contribution per assigned customer",
    }}

    # ---- randomisation validation
    n_t, n_c = len(t), len(c)
    expected = (n_t + n_c) / 2
    chi2_srm = (n_t - expected) ** 2 / expected + (n_c - expected) ** 2 / expected
    city_tab = pd.crosstab(cust.customer_city, cust.experiment_group)
    chi2_city, p_city, _, _ = stats.chi2_contingency(city_tab)
    balance = {}
    for col, kind in [("pre_orders", "cont"), ("pre_gmv", "cont"),
                      ("tenure_days_at_launch", "cont"), ("pre_converted", "prop")]:
        tv, cv = t[col].astype(float), c[col].astype(float)
        test = (two_proportion(int(tv.sum()), n_t, int(cv.sum()), n_c)
                if kind == "prop" else welch(tv, cv))
        balance[col] = {"treatment": float(tv.mean()), "control": float(cv.mean()),
                        "smd": smd(tv, cv), "p_value": test["p_value"]}
    for city in sorted(cust.customer_city.dropna().unique()):
        tv = (t.customer_city == city).astype(float)
        cv = (c.customer_city == city).astype(float)
        balance[f"city_{city}"] = {"treatment": float(tv.mean()),
                                   "control": float(cv.mean()),
                                   "smd": smd(tv, cv),
                                   "p_value": two_proportion(
                                       int(tv.sum()), n_t, int(cv.sum()), n_c)["p_value"]}
    R["randomisation"] = {
        "srm_chi2": float(chi2_srm),
        "srm_p_value": float(stats.chi2.sf(chi2_srm, 1)),
        "unique_customers": int(cust.customer_id.nunique()),
        "missing_city": int(cust.customer_city.isna().sum()),
        "city_chi2_p_value": float(p_city),
        "balance": balance,
        "max_abs_smd": float(max(abs(v["smd"]) for v in balance.values())),
    }
    fees = frames["fee_compliance"]
    comp = {}
    for (grp, band), sub in fees.groupby(["experiment_group", "band"]):
        total = sub.orders.sum()
        comp[f"{grp}_{band}"] = {
            str(float(r.delivery_fee)): float(r.orders / total)
            for r in sub.itertuples()}
        comp[f"{grp}_{band}_orders"] = int(total)
    R["compliance"] = comp

    # ---- experiment metrics (customer-level)
    def cont_metric(col_t, col_c=None):
        col_c = col_c or col_t
        tv, cv = t[col_t].astype(float), c[col_c].astype(float)
        out = welch(tv, cv)
        out.update(treatment=float(tv.mean()), control=float(cv.mean()))
        return out

    metrics = {}
    conv = two_proportion(int(t.night_converted.sum()), n_t,
                          int(c.night_converted.sum()), n_c)
    conv.update(treatment=float(t.night_converted.mean()),
                control=float(c.night_converted.mean()))
    metrics["night_conversion_rate"] = conv
    metrics["night_orders_per_assigned"] = cont_metric("night_orders")
    metrics["night_gmv_per_assigned"] = cont_metric("night_gmv")
    metrics["night_contribution_per_assigned"] = cont_metric("night_contribution")
    metrics["night_var_contribution_per_assigned"] = cont_metric(
        "night_var_contribution")
    metrics["night_fee_revenue_per_assigned"] = cont_metric("night_fees")
    cust_total = cust.assign(total_contribution=cust.night_contribution
                             + cust.day_contribution)
    tt = cust_total[cust_total.experiment_group == TREAT]
    cc = cust_total[cust_total.experiment_group == CONTROL]
    tot = welch(tt.total_contribution, cc.total_contribution)
    tot.update(treatment=float(tt.total_contribution.mean()),
               control=float(cc.total_contribution.mean()))
    metrics["total_contribution_per_assigned"] = tot
    # Combined day+night VARIABLE contribution (exploratory secondary):
    # night variable contribution plus day contribution (day orders carry
    # no allocated store cost, so day contribution is already variable).
    cust_total = cust_total.assign(
        total_var_contribution=cust_total.night_var_contribution
        + cust_total.day_contribution)
    tt = cust_total[cust_total.experiment_group == TREAT]
    cc = cust_total[cust_total.experiment_group == CONTROL]
    tot_var = welch(tt.total_var_contribution, cc.total_var_contribution)
    tot_var.update(treatment=float(tt.total_var_contribution.mean()),
                   control=float(cc.total_var_contribution.mean()))
    metrics["total_var_contribution_per_assigned"] = tot_var
    metrics["day_orders_per_assigned"] = cont_metric("day_orders")
    metrics["day_contribution_per_assigned"] = cont_metric("day_contribution")
    metrics["night_var_contribution_refund_adj_per_assigned"] = cont_metric(
        "night_var_contribution_refund_adj")

    # ratio metrics via customer bootstrap
    aov = bootstrap_ratio(t.night_gmv, t.night_orders, c.night_gmv, c.night_orders)
    aov.update(treatment=float(t.night_gmv.sum() / t.night_orders.sum()),
               control=float(c.night_gmv.sum() / c.night_orders.sum()))
    metrics["night_aov"] = aov
    mpo = bootstrap_ratio(t.night_contribution, t.night_orders,
                          c.night_contribution, c.night_orders)
    mpo.update(treatment=float(t.night_contribution.sum() / t.night_orders.sum()),
               control=float(c.night_contribution.sum() / c.night_orders.sum()))
    metrics["night_contribution_per_order"] = mpo
    vmpo = bootstrap_ratio(t.night_var_contribution, t.night_orders,
                           c.night_var_contribution, c.night_orders)
    vmpo.update(treatment=float(t.night_var_contribution.sum() / t.night_orders.sum()),
                control=float(c.night_var_contribution.sum() / c.night_orders.sum()))
    metrics["night_var_contribution_per_order"] = vmpo
    # conditional frequency: descriptive only (conditions on post-treatment
    # purchase, so groups are no longer comparable by randomisation)
    tb, cb = t[t.night_orders > 0], c[c.night_orders > 0]
    cond = bootstrap_ratio(tb.night_orders, np.ones(len(tb)),
                           cb.night_orders, np.ones(len(cb)))
    cond.update(treatment=float(tb.night_orders.mean()),
                control=float(cb.night_orders.mean()),
                treatment_buyers=int(len(tb)), control_buyers=int(len(cb)))
    metrics["conditional_frequency_descriptive"] = cond

    for name, m in metrics.items():
        m["relative_lift"] = (float(m["diff"] / m["control"])
                              if m["control"] not in (0, 0.0) else None)
        m["significant_05"] = bool(m["p_value"] < ALPHA)
    secondary = {k: v["p_value"] for k, v in metrics.items()
                 if k != "night_var_contribution_per_assigned"}
    for k, p_adj in holm(secondary).items():
        metrics[k]["p_value_holm"] = p_adj
        metrics[k]["significant_05_holm"] = bool(p_adj < ALPHA)
    metrics["night_var_contribution_per_assigned"]["significant_05_holm"] = None
    R["metrics"] = metrics

    # ---- novelty: weekly panel, full denominator each week
    wk = frames["customer_week_experiment"]
    weekly = []
    for w in range(1, 9):
        sub = wk[wk.week_index == w]
        tw = sub[sub.experiment_group == TREAT]
        cw = sub[sub.experiment_group == CONTROL]
        freq = welch(tw.night_orders, cw.night_orders)
        varc = welch(tw.night_var_contribution, cw.night_var_contribution)
        weekly.append({
            "week": w, "week_start": str(sub.week_start.iloc[0].date()),
            "conversion_treatment": float(tw.night_converted.mean()),
            "conversion_control": float(cw.night_converted.mean()),
            "freq_treatment": float(tw.night_orders.mean()),
            "freq_control": float(cw.night_orders.mean()),
            "freq_diff": freq["diff"], "freq_ci_low": freq["ci_low"],
            "freq_ci_high": freq["ci_high"], "freq_p_value": freq["p_value"],
            "freq_relative_lift": float(freq["diff"] / cw.night_orders.mean()),
            "aov_treatment": float(tw.night_gmv.sum() / tw.night_orders.sum()),
            "aov_control": float(cw.night_gmv.sum() / cw.night_orders.sum()),
            "var_contrib_treatment": float(tw.night_var_contribution.mean()),
            "var_contrib_control": float(cw.night_var_contribution.mean()),
            "var_contrib_diff": varc["diff"],
            "var_contrib_ci_low": varc["ci_low"],
            "var_contrib_ci_high": varc["ci_high"],
            "night_orders_total": int(sub.night_orders.sum()),
        })
    R["weekly"] = weekly

    def pooled(weeks):
        sub = wk[wk.week_index.isin(weeks)].groupby(
            ["customer_id", "experiment_group"], as_index=False).agg(
            night_orders=("night_orders", "sum"),
            night_var_contribution=("night_var_contribution", "sum"))
        tw = sub[sub.experiment_group == TREAT]
        cw = sub[sub.experiment_group == CONTROL]
        return {"freq": welch(tw.night_orders, cw.night_orders),
                "freq_treatment": float(tw.night_orders.mean()),
                "freq_control": float(cw.night_orders.mean()),
                "var_contrib": welch(tw.night_var_contribution,
                                     cw.night_var_contribution)}
    R["novelty_early_vs_late"] = {"weeks_1_2": pooled([1, 2]),
                                  "weeks_7_8": pooled([7, 8])}
    # treatment x linear-week interaction, customer-clustered SEs
    panel = wk.copy()
    panel["treat"] = (panel.experiment_group == TREAT).astype(float)
    panel["week_c"] = panel.week_index - 1
    for outcome in ("night_orders", "night_var_contribution"):
        dummies = pd.get_dummies(panel.week_index, prefix="w",
                                 drop_first=True).astype(float)
        X = np.column_stack([np.ones(len(panel)), panel.treat,
                             dummies.values,
                             panel.treat * panel.week_c])
        beta, se, p = ols_clustered(panel[outcome], X, panel.customer_id.values)
        R.setdefault("interaction", {})[outcome] = {
            "treat_effect_week1": float(beta[1]),
            "treat_x_week_trend": float(beta[-1]),
            "trend_se_clustered": float(se[-1]),
            "trend_p_value": float(p[-1]),
            "trend_ci_low": float(beta[-1] - 1.96 * se[-1]),
            "trend_ci_high": float(beta[-1] + 1.96 * se[-1]),
        }

    # ---- incremental economics per 1,000 assigned customers
    per1000 = lambda name: metrics[name]["diff"] * 1000
    # variable margin per night order excluding delivery fee (pooled):
    var_excl_fee = ((cust.night_var_contribution.sum() - cust.night_fees.sum())
                    / cust.night_orders.sum())
    control_freq = metrics["night_orders_per_assigned"]["control"]
    fee_forgone_per_assigned = control_freq * NIGHT_FEE_CONTROL
    if var_excl_fee > 0:
        breakeven_lift = NIGHT_FEE_CONTROL / var_excl_fee
        breakeven_orders = control_freq * breakeven_lift
    else:
        breakeven_lift = breakeven_orders = None
    incr_orders = per1000("night_orders_per_assigned")
    R["economics_per_1000_assigned"] = {
        "incremental_night_orders": float(incr_orders),
        "incremental_night_gmv": float(per1000("night_gmv_per_assigned")),
        "change_fee_revenue": float(per1000("night_fee_revenue_per_assigned")),
        "change_var_contribution": float(
            per1000("night_var_contribution_per_assigned")),
        "change_var_contribution_refund_adj": float(
            per1000("night_var_contribution_refund_adj_per_assigned")),
        "change_accounting_contribution_night": float(
            per1000("night_contribution_per_assigned")),
        "change_total_contribution_day_night": float(
            per1000("total_contribution_per_assigned")),
        "change_total_var_contribution_day_night": float(
            per1000("total_var_contribution_per_assigned")),
        "change_day_contribution": float(per1000("day_contribution_per_assigned")),
        "fee_forgone_per_incremental_order": float(
            -per1000("night_fee_revenue_per_assigned") / incr_orders)
        if incr_orders > 0 else None,
        "net_var_cost_per_incremental_order": float(
            -per1000("night_var_contribution_per_assigned") / incr_orders)
        if incr_orders > 0 else None,
        "var_margin_per_night_order_excl_fee": float(var_excl_fee),
        "breakeven_incremental_lift_pct": (float(breakeven_lift * 100)
                                           if breakeven_lift else None),
        "breakeven_incremental_orders_per_assigned": (
            float(breakeven_orders) if breakeven_orders else None),
        "actual_lift_pct": float(
            metrics["night_orders_per_assigned"]["relative_lift"] * 100),
    }
    sn = frames["store_nights"].iloc[0]
    R["fixed_store_cost"] = {
        "store_nights": int(sn.store_nights),
        "total_cost": float(sn.total_cost), "unallocated": float(sn.unallocated),
        "allocated_per_assigned_customer": float(
            cust.night_allocated_store_cost.sum() / len(cust)),
    }

    # ---- exploratory city segments
    cities = {}
    for city, sub in cust.groupby("customer_city"):
        tc, cc2 = sub[sub.experiment_group == TREAT], sub[sub.experiment_group == CONTROL]
        f = welch(tc.night_orders, cc2.night_orders)
        v = welch(tc.night_var_contribution, cc2.night_var_contribution)
        cities[city] = {
            "assigned": int(len(sub)),
            "freq_treatment": float(tc.night_orders.mean()),
            "freq_control": float(cc2.night_orders.mean()),
            "freq_diff": f["diff"], "freq_p_value": f["p_value"],
            "var_contrib_diff": v["diff"], "var_contrib_p_value": v["p_value"],
            "var_contrib_treatment": float(tc.night_var_contribution.mean()),
            "var_contrib_control": float(cc2.night_var_contribution.mean()),
        }
    R["city_segments_exploratory"] = cities
    R["group_totals"] = frames["experiment_group_totals"].to_dict("records")
    return R


# ----------------------------------------------------------------- figures
def make_figures(R: dict, outdir: Path) -> list[str]:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    outdir.mkdir(parents=True, exist_ok=True)
    paths = []

    # 1. treatment-effect CI chart (key metrics, absolute effects)
    keys = [("night_conversion_rate", "Conversion (pp)", 100),
            ("night_orders_per_assigned", "Night orders / assigned", 1),
            ("night_gmv_per_assigned", "Night GMV / assigned (Rs)", 1),
            ("night_fee_revenue_per_assigned", "Fee revenue / assigned (Rs)", 1),
            ("night_var_contribution_per_assigned",
             "PRIMARY: var. contribution / assigned (Rs)", 1),
            ("night_contribution_per_assigned",
             "Accounting contribution / assigned (Rs)", 1),
            ("total_var_contribution_per_assigned",
             "Day+night VARIABLE contribution / assigned (Rs)", 1),
            ("total_contribution_per_assigned",
             "Day+night accounting contribution / assigned (Rs)", 1),
            ("day_contribution_per_assigned", "Day contribution / assigned (Rs)", 1)]
    fig, axes = plt.subplots(len(keys), 1, figsize=(9, 7), sharex=False)
    for ax, (key, label, scale) in zip(axes, keys):
        m = R["metrics"][key]
        d, lo, hi = m["diff"] * scale, m["ci_low"] * scale, m["ci_high"] * scale
        colour = "#1a7f37" if lo > 0 else "#b42318" if hi < 0 else "#666666"
        ax.errorbar([d], [0], xerr=[[d - lo], [hi - d]], fmt="o",
                    color=colour, ecolor=colour, capsize=4)
        ax.axvline(0, color="black", lw=0.8)
        ax.set_yticks([])
        ax.set_ylabel(label, fontsize=8, rotation=0, ha="right", va="center")
        ax.tick_params(labelsize=8)
        ax.set_title(f"{d:+.3f}  [{lo:+.3f}, {hi:+.3f}]  p={m['p_value']:.3g}",
                     fontsize=8, loc="left")
    fig.suptitle("Free night delivery: treatment effects with 95% CIs "
                 "(customer-level, ITT)", fontsize=11)
    fig.tight_layout()
    p = outdir / "treatment_effects_ci.svg"
    fig.savefig(p, dpi=160); plt.close(fig); paths.append(str(p))

    # 2. weekly novelty chart
    wk = pd.DataFrame(R["weekly"])
    fig, axes = plt.subplots(2, 1, figsize=(9, 6.5), sharex=True)
    axes[0].errorbar(wk.week, wk.freq_diff,
                     yerr=[wk.freq_diff - wk.freq_ci_low,
                           wk.freq_ci_high - wk.freq_diff],
                     fmt="o-", capsize=3, label="Orders/assigned effect")
    axes[0].axhline(0, color="black", lw=0.8)
    axes[0].set_ylabel("Night orders / assigned\n(treatment - control)")
    axes[0].set_title("Weekly treatment effect (full assigned denominator "
                      "each week), 95% CI")
    axes[0].grid(alpha=0.3)
    axes[1].errorbar(wk.week, wk.var_contrib_diff,
                     yerr=[wk.var_contrib_diff - wk.var_contrib_ci_low,
                           wk.var_contrib_ci_high - wk.var_contrib_diff],
                     fmt="s-", color="#b42318", capsize=3)
    axes[1].axhline(0, color="black", lw=0.8)
    axes[1].set_ylabel("Var. contribution / assigned (Rs)\n(treatment - control)")
    axes[1].set_xlabel("Post-launch week")
    axes[1].set_xticks(wk.week)
    axes[1].grid(alpha=0.3)
    fig.tight_layout()
    p = outdir / "weekly_novelty.svg"
    fig.savefig(p, dpi=160); plt.close(fig); paths.append(str(p))

    # 3. incremental economics per 1,000 assigned
    e = R["economics_per_1000_assigned"]
    labels = ["Fee revenue\nchange", "Incremental orders'\nvariable margin*",
              "Net variable\ncontribution change",
              "Accounting (incl. allocated\nfixed store cost) change"]
    # decompose: net = fee change + margin on incremental orders + other
    # (basket/mix differences); show fee + residual so bars sum to net.
    residual = e["change_var_contribution"] - e["change_fee_revenue"]
    values = [e["change_fee_revenue"], residual,
              e["change_var_contribution"],
              e["change_accounting_contribution_night"]]
    fig, ax = plt.subplots(figsize=(9, 4.8))
    colours = ["#b42318" if v < 0 else "#1a7f37" for v in values]
    ax.bar(labels, values, color=colours)
    ax.axhline(0, color="black", lw=0.8)
    for i, v in enumerate(values):
        ax.text(i, v + (300 if v >= 0 else -700), f"Rs {v:,.0f}",
                ha="center", fontsize=9)
    ax.set_ylabel("Rs per 1,000 assigned customers (8 weeks)")
    ax.set_title("Incremental economics of free night delivery\n"
                 "*residual: margin from extra orders and basket mix")
    ax.tick_params(labelsize=8)
    fig.tight_layout()
    p = outdir / "incremental_economics.svg"
    fig.savefig(p, dpi=160); plt.close(fig); paths.append(str(p))
    return paths


def main() -> None:
    frames = load_frames()
    R = analyse(frames)
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports" / "experiment_results.json").write_text(
        json.dumps(R, indent=2, default=float))
    figs = make_figures(R, ROOT / "reports" / "figures")
    from experiment_report import write_report  # noqa: E402  (src on path via run)
    write_report(R, ROOT / "reports" / "experiment_analysis.md")
    m = R["metrics"]
    print("assigned", R["design"]["assigned_total"],
          "primary diff Rs", round(m["night_var_contribution_per_assigned"]["diff"], 2),
          "p", m["night_var_contribution_per_assigned"]["p_value"])
    print("figures:", figs)


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    main()
