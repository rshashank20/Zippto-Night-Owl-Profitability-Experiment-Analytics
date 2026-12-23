"""Module 4 tests: statistics helpers, ITT denominators, no hardcoding."""
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from experiment_analysis import (bootstrap_ratio, holm, smd,  # noqa: E402
                                 two_proportion, welch)

R = json.loads((ROOT / "reports/experiment_results.json").read_text())


def test_welch_known_difference():
    rng = np.random.default_rng(1)
    out = welch(rng.normal(10, 1, 500), rng.normal(8, 1, 500))
    assert out["ci_low"] < 2 < out["ci_high"] and out["p_value"] < 0.001


def test_two_proportion_pp():
    out = two_proportion(50, 100, 40, 100)
    assert abs(out["diff"] - 0.10) < 1e-12
    assert out["ci_low"] < out["diff"] < out["ci_high"]


def test_smd_zero_when_identical():
    x = np.arange(100.0)
    assert smd(x, x) == 0.0


def test_bootstrap_ratio_reproducible_and_ratio_based():
    num = np.array([100.0, 300.0, 200.0] * 50)
    den = np.array([1.0, 2.0, 1.0] * 50)
    r1 = bootstrap_ratio(num, den, num / 2, den, n_boot=500, seed=3)
    r2 = bootstrap_ratio(num, den, num / 2, den, n_boot=500, seed=3)
    assert r1 == r2
    assert abs(r1["diff"] - (num.sum() / den.sum()
                             - (num / 2).sum() / den.sum())) < 1e-9


def test_holm_monotone_and_bounded():
    adj = holm({"a": 0.01, "b": 0.04, "c": 0.5})
    assert adj["a"] <= adj["b"] <= adj["c"] <= 1.0
    assert adj["a"] >= 0.01


def test_itt_denominators_include_zero_order_customers():
    d = R["design"]
    assert d["assigned_treatment"] + d["assigned_control"] == d["assigned_total"]
    buyers = sum(g["night_buyers"] for g in R["group_totals"])
    assert buyers < d["assigned_total"]  # zero-order customers retained
    conv = R["metrics"]["night_conversion_rate"]
    gt = {g["experiment_group"]: g for g in R["group_totals"]}
    assert abs(conv["treatment"] - gt["free_delivery"]["night_buyers"]
               / d["assigned_treatment"]) < 1e-9


def test_q12_reconciles_with_group_totals():
    gt = {g["experiment_group"]: g for g in R["group_totals"]}
    m = R["metrics"]["night_orders_per_assigned"]
    assert abs(m["treatment"] - gt["free_delivery"]["night_orders"]
               / R["design"]["assigned_treatment"]) < 1e-9
    assert abs(m["control"] - gt["control"]["night_orders"]
               / R["design"]["assigned_control"]) < 1e-9


def test_weekly_sums_to_overall():
    total = sum(w["night_orders_total"] for w in R["weekly"])
    assert total == sum(g["night_orders"] for g in R["group_totals"])
    assert len(R["weekly"]) == 8


def test_primary_ci_and_bootstrap_config():
    prim = R["metrics"]["night_var_contribution_per_assigned"]
    assert prim["ci_low"] < prim["diff"] < prim["ci_high"]
    assert R["design"]["bootstrap_reps"] >= 5000


def test_no_hardcoded_headline_results():
    # Headline answers must be computed, not pasted as literals.
    banned = ["0.7467", "0.6501", "14.85", "-12.48", "29343", "29,343"]
    for rel in ("sql/04_experiment_analysis.sql", "src/experiment_analysis.py",
                "src/experiment_report.py"):
        text = (ROOT / rel).read_text()
        for b in banned:
            assert b not in text, f"{b} hardcoded in {rel}"


def test_figures_exist():
    for name in ("treatment_effects_ci.svg", "weekly_novelty.svg",
                 "incremental_economics.svg"):
        p = ROOT / "reports/figures" / name
        assert p.exists() and p.stat().st_size > 10_000


def test_combined_day_night_variable_contribution():
    m = R["metrics"]
    tv = m["total_var_contribution_per_assigned"]
    # decomposition identity, no hardcoded headline values
    assert abs(tv["diff"] - (m["night_var_contribution_per_assigned"]["diff"]
                             + m["day_contribution_per_assigned"]["diff"])) < 1e-9
    assert tv["ci_low"] < tv["diff"] < tv["ci_high"]
    assert tv["control"] > 0  # positive material base: relative lift shown
    assert abs(tv["relative_lift"] - tv["diff"] / tv["control"]) < 1e-12


def test_holm_family_includes_combined_var_excludes_primary():
    m = R["metrics"]
    prim = m["night_var_contribution_per_assigned"]
    assert "p_value_holm" not in prim
    for k, v in m.items():
        if k == "night_var_contribution_per_assigned":
            continue
        assert "p_value_holm" in v and v["p_value_holm"] >= v["p_value"] - 1e-12
        assert v["significant_05_holm"] == (v["p_value_holm"] < 0.05)
        assert v["significant_05"] == (v["p_value"] < 0.05)


def test_primary_relative_lift_positive_base():
    prim = R["metrics"]["night_var_contribution_per_assigned"]
    assert prim["control"] > 0
    assert abs(prim["relative_lift"] - prim["diff"] / prim["control"]) < 1e-12


def test_wording_audit_fixes():
    report = (ROOT / "reports/experiment_analysis.md").read_text()
    assert "pre-declared" not in report
    assert "no daytime offset" not in report
    assert "Selected primary outcome" in report
    assert "statistically indistinguishable from zero" in report
    assert "positive but uncertain" in report
