"""Independent Pandas validation of Module 4 (no SQL views used).

Recomputes assignment counts, Q12, group financial totals, weekly sums,
zero-order inclusion and customer-level aggregation directly from the
cleaned parquet + raw assignment/customers files, and compares against
reports/experiment_results.json. Also checks bootstrap reproducibility
(same seed -> identical result) and CI sanity.
Run from repo root: python src/validate_experiment.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from experiment_analysis import bootstrap_ratio  # noqa: E402

CHECKS = []


def check(name, ok, detail=""):
    CHECKS.append((name, bool(ok), detail))
    print(("PASS" if ok else "FAIL"), name, detail)


def main() -> int:
    R = json.loads((ROOT / "reports/experiment_results.json").read_text())
    assign = pd.read_csv(ROOT / "data/raw/experiment_assignment.csv")
    orders = pd.read_parquet(ROOT / "data/processed/clean_orders.parquet")
    delivered = orders[orders.status == "DELIVERED"].copy()
    refunds = orders[orders.status == "REFUNDED"].groupby(
        "original_order_id").gmv.sum().rename("refund_gmv")
    delivered = delivered.join(refunds, on="order_id")
    delivered["refund_gmv"] = delivered.refund_gmv.fillna(0.0)
    rider = pd.read_csv(ROOT / "data/raw/cost_rider_by_hour.csv").set_index(
        "hour").rider_cost_per_order
    delivered["net_revenue"] = 0.22 * (delivered.gmv - delivered.discount) \
        + delivered.delivery_fee
    delivered["var_contribution"] = delivered.net_revenue \
        - delivered.hour_ist.map(rider) - 7.0
    post = delivered[delivered.since_launch]
    night = post[post.is_night].merge(assign, on="customer_id")

    check("assigned total", len(assign) == R["design"]["assigned_total"],
          f"{len(assign)}")
    check("assigned by group",
          (assign.experiment_group == "free_delivery").sum()
          == R["design"]["assigned_treatment"]
          and (assign.experiment_group == "control").sum()
          == R["design"]["assigned_control"])
    check("assignment unique", assign.customer_id.is_unique)

    # Q12 reconciliation
    freq = night.groupby("experiment_group").size() / assign.groupby(
        "experiment_group").size()
    m = R["metrics"]["night_orders_per_assigned"]
    check("Q12 treatment freq", abs(freq["free_delivery"] - m["treatment"]) < 1e-9,
          f"{freq['free_delivery']:.4f}")
    check("Q12 control freq", abs(freq["control"] - m["control"]) < 1e-9,
          f"{freq['control']:.4f}")
    check("Q12 lift", abs(freq["free_delivery"] / freq["control"] - 1
                          - m["relative_lift"]) < 1e-9,
          f"{freq['free_delivery']/freq['control']-1:+.2%}")
    check("night order total", len(night) == sum(
        g["night_orders"] for g in R["group_totals"]), f"{len(night)}")

    # group financial totals (variable contribution, fees, GMV)
    for grp in ("free_delivery", "control"):
        sub = night[night.experiment_group == grp]
        gt = next(g for g in R["group_totals"] if g["experiment_group"] == grp)
        check(f"{grp} night GMV", abs(sub.gmv.sum() - gt["night_gmv"]) < 0.01)
        check(f"{grp} night fees", abs(sub.delivery_fee.sum() - gt["night_fees"]) < 0.01)
        check(f"{grp} var contribution",
              abs(sub.var_contribution.sum() - gt["night_var_contribution"]) < 0.01)
        check(f"{grp} buyers", sub.customer_id.nunique() == gt["night_buyers"])

    # zero-order inclusion: customer frame covers every assigned customer
    buyers = set(night.customer_id)
    check("zero-night-order customers exist in denominator",
          len(assign) - len(buyers) > 0, f"{len(assign)-len(buyers)}")
    conv_t = night[night.experiment_group == "free_delivery"].customer_id.nunique() \
        / R["design"]["assigned_treatment"]
    check("conversion treatment (ITT denominator)",
          abs(conv_t - R["metrics"]["night_conversion_rate"]["treatment"]) < 1e-9)

    # weekly vs overall
    weekly_total = sum(w["night_orders_total"] for w in R["weekly"])
    check("weekly night orders sum to overall", weekly_total == len(night),
          f"{weekly_total} vs {len(night)}")
    night_wk = night.assign(
        wk=((night.created_at_ist.dt.normalize()
             - pd.Timestamp("2026-09-28")).dt.days // 7) + 1)
    check("8 weekly buckets", sorted(night_wk.wk.unique()) == list(range(1, 9)))

    # primary outcome recomputed at customer level
    cust_var = night.groupby(["customer_id", "experiment_group"]) \
        .var_contribution.sum().reset_index()
    full = assign.merge(cust_var, on=["customer_id", "experiment_group"],
                        how="left").fillna({"var_contribution": 0.0})
    check("customer frame = assigned", len(full) == len(assign))
    diff = (full[full.experiment_group == "free_delivery"].var_contribution.mean()
            - full[full.experiment_group == "control"].var_contribution.mean())
    prim = R["metrics"]["night_var_contribution_per_assigned"]
    check("primary diff", abs(diff - prim["diff"]) < 1e-9, f"{diff:.4f}")
    check("primary CI contains diff, ordered",
          prim["ci_low"] < prim["diff"] < prim["ci_high"])
    for name, mm in R["metrics"].items():
        if not (mm["ci_low"] <= mm["diff"] <= mm["ci_high"]):
            check(f"CI sanity {name}", False)
    check("all metric CIs contain their diff", True)

    # combined day+night VARIABLE contribution (exploratory secondary):
    # night var contribution + day var contribution (day has no allocated
    # store cost), customer-level, ITT denominator
    day = post[~post.is_night].merge(assign, on="customer_id")
    cust_total_var = pd.concat([
        night.groupby(["customer_id", "experiment_group"]).var_contribution.sum(),
        day.groupby(["customer_id", "experiment_group"]).var_contribution.sum(),
    ]).groupby(level=[0, 1]).sum().reset_index()
    full_tv = assign.merge(cust_total_var,
                           on=["customer_id", "experiment_group"],
                           how="left").fillna({"var_contribution": 0.0})
    tv = R["metrics"]["total_var_contribution_per_assigned"]
    for grp, key in (("free_delivery", "treatment"), ("control", "control")):
        val = full_tv[full_tv.experiment_group == grp].var_contribution.mean()
        check(f"combined var contribution {key}", abs(val - tv[key]) < 1e-9,
              f"{val:.4f}")
    check("combined var = night var + day contribution diffs",
          abs(tv["diff"] - (prim["diff"]
              + R["metrics"]["day_contribution_per_assigned"]["diff"])) < 1e-9,
          f"{tv['diff']:.4f}")
    check("combined var CI contains diff, ordered",
          tv["ci_low"] < tv["diff"] < tv["ci_high"])
    # Holm: every secondary adjusted, primary excluded, adjusted >= raw
    secondaries = {k: v for k, v in R["metrics"].items()
                   if k != "night_var_contribution_per_assigned"}
    check("Holm present for all secondaries incl. combined var",
          all("p_value_holm" in v for v in secondaries.values())
          and "p_value_holm" not in prim)
    check("Holm adjusted >= unadjusted",
          all(v["p_value_holm"] >= v["p_value"] - 1e-12
              for v in secondaries.values()))

    # bootstrap reproducibility + ratio definition (AOV)
    rng = np.random.default_rng(0)
    a, b = rng.normal(500, 100, 200), rng.integers(1, 5, 200).astype(float)
    r1 = bootstrap_ratio(a * b, b, a, np.ones(200), n_boot=500, seed=7)
    r2 = bootstrap_ratio(a * b, b, a, np.ones(200), n_boot=500, seed=7)
    check("bootstrap reproducible under fixed seed", r1 == r2)
    aov = R["metrics"]["night_aov"]
    check("AOV treatment = GMV/orders",
          abs(aov["treatment"] - night[night.experiment_group == "free_delivery"]
              .gmv.mean()) < 1e-9)

    failed = [c for c in CHECKS if not c[1]]
    print(f"\n{len(CHECKS)-len(failed)}/{len(CHECKS)} checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
