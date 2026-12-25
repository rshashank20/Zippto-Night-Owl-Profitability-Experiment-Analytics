"""Bonus 1 tests: cohort partition, windows, independent recomputation,
bootstrap CI sanity, experiment reconciliation, SQL/notebook artefacts."""
import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from customer_behaviour import _bootstrap_sums, _summarise_diff  # noqa: E402

R = json.loads((ROOT / "reports/customer_behaviour_results.json").read_text())
D = json.loads((ROOT / "dashboard/data/customer_behaviour.json").read_text())
E = json.loads((ROOT / "reports/experiment_results.json").read_text())


def test_json_structure_and_bootstrap_config():
    for key in ("metadata", "reconciliation", "cohorts", "metrics",
                "comparisons", "sensitivity_conditional_on_day_activity",
                "weekly_post", "weekly_pre", "experiment_spillover",
                "interpretation"):
        assert key in R, key
    assert R["metadata"]["descriptive_not_causal"] is True
    boot = R["metadata"]["bootstrap"]
    assert boot["reps"] >= 2000 and boot["seed"] == 42
    assert len(R["weekly_post"]) == 8 and len(R["weekly_pre"]) == 8


def test_cohort_partition_sums_to_assigned():
    counts = {c: R["cohorts"][c]["customers"]
              for c in ("night_user", "day_only", "neither")}
    assert sum(counts.values()) == 42000
    assert R["reconciliation"]["assigned_customers"] == 42000
    assert R["reconciliation"]["cohort_partition_sum"] == 42000
    shares = sum(R["cohorts"][c]["share_of_assigned"] for c in counts)
    assert shares == pytest.approx(1.0)
    # night users hold every post-launch night order; others hold none
    assert R["cohorts"]["night_user"]["post_night_orders"] == \
        R["reconciliation"]["post_night_orders_total"]
    assert R["cohorts"]["day_only"]["post_night_orders"] == 0
    assert R["cohorts"]["neither"]["post_night_orders"] == 0
    # day-only active share post is 100% by construction
    assert R["metrics"]["post"]["day_only"]["active_day_share"] == 1.0
    assert R["metrics"]["post"]["neither"]["day_orders"] == 0


def test_windows_are_56_days_each_and_contiguous():
    d = R["metadata"]["definitions"]
    pre, post = d["pre_window"], d["post_window"]
    assert pre == {"start": "2026-08-03", "end": "2026-09-27", "days": 56}
    assert post == {"start": "2026-09-28", "end": "2026-11-22", "days": 56}
    gap = (date.fromisoformat(post["start"])
           - date.fromisoformat(pre["end"])).days
    assert gap == 1
    recon = R["reconciliation"]
    assert recon["first_delivered_date"] == pre["start"]
    assert recon["last_delivered_date"] == post["end"]
    assert recon["delivered_outside_windows"] == 0
    assert recon["pre_launch_night_orders"] == 0
    assert recon["pre_window_days_with_delivered_orders"] == 56
    assert recon["post_window_days_with_delivered_orders"] == 56


def test_metrics_recomputed_independently_from_parquet():
    """Recompute cohorts + daytime metrics in pandas, replicating the
    contribution formula directly (daytime orders carry no allocated
    night store cost), without sql/05 or the module's aggregation."""
    orders = pd.read_parquet(ROOT / "data/processed/clean_orders.parquet")
    delivered = orders[orders.status == "DELIVERED"].copy()
    assert len(delivered) == R["reconciliation"]["delivered_orders"]
    rider = pd.read_csv(ROOT / "data/raw/cost_rider_by_hour.csv")
    delivered = delivered.merge(rider, left_on="hour_ist", right_on="hour")
    delivered["contribution"] = (0.22 * (delivered.gmv - delivered.discount)
                                 + delivered.delivery_fee
                                 - delivered.rider_cost_per_order - 7.0)
    delivered["order_date"] = delivered.created_at_ist.dt.date
    assigned = pd.read_csv(ROOT / "data/raw/experiment_assignment.csv")
    post = delivered[(delivered.order_date >= date(2026, 9, 28))
                     & (delivered.order_date <= date(2026, 11, 22))]
    night_ids = set(post.loc[post.is_night, "customer_id"])
    day_ids = set(post.loc[~post.is_night, "customer_id"]) - night_ids

    def cohort(cid):
        return ("night_user" if cid in night_ids
                else "day_only" if cid in day_ids else "neither")

    assigned["cohort"] = assigned.customer_id.map(cohort)
    for name, group in assigned.groupby("cohort"):
        assert len(group) == R["cohorts"][name]["customers"]
    for period, (lo, hi) in {"pre": (date(2026, 8, 3), date(2026, 9, 27)),
                             "post": (date(2026, 9, 28),
                                      date(2026, 11, 22))}.items():
        day = delivered[(delivered.order_date >= lo)
                        & (delivered.order_date <= hi) & ~delivered.is_night]
        per_customer = day.groupby("customer_id").agg(
            orders=("order_id", "count"), gmv=("gmv", "sum"),
            contribution=("contribution", "sum"))
        frame = assigned.set_index("customer_id").join(per_customer)
        frame[["orders", "gmv", "contribution"]] = \
            frame[["orders", "gmv", "contribution"]].fillna(0)
        for name, group in frame.groupby("cohort"):
            m = R["metrics"][period][name]
            assert group.orders.sum() == m["day_orders"]
            assert group.orders.mean() == pytest.approx(
                m["day_orders_per_customer"], abs=1e-9)
            assert group.gmv.mean() == pytest.approx(
                m["day_gmv_per_customer"], abs=1e-6)
            assert group.contribution.mean() == pytest.approx(
                m["day_contribution_per_customer"], abs=1e-6)
            assert (group.orders >= 2).mean() == pytest.approx(
                m["repeat_rate"], abs=1e-12)
            if group.orders.sum():
                assert group.gmv.sum() / group.orders.sum() == \
                    pytest.approx(m["aov"], abs=1e-9)


def test_comparison_identities_and_cis_contain_diff():
    comp = R["comparisons"]
    for metric, did in comp["diff_in_diff"].items():
        post = comp["post_diff_night_minus_day_only"][metric]["diff"]
        pre = comp["pre_diff_night_minus_day_only"][metric]["diff"]
        change_n = comp["change_post_minus_pre"]["night_user"][metric]["diff"]
        change_d = comp["change_post_minus_pre"]["day_only"][metric]["diff"]
        assert did["diff"] == pytest.approx(post - pre, abs=1e-9)
        assert did["diff"] == pytest.approx(change_n - change_d, abs=1e-9)
        # point diffs match the published cohort means
        for period in ("pre", "post"):
            expected = (R["metrics"][period]["night_user"][metric]
                        - R["metrics"][period]["day_only"][metric])
            got = comp[f"{period}_diff_night_minus_day_only"][metric]["diff"]
            assert got == pytest.approx(expected, abs=1e-9)
    groups = [comp["pre_diff_night_minus_day_only"],
              comp["post_diff_night_minus_day_only"],
              comp["diff_in_diff"],
              comp["change_post_minus_pre"]["night_user"],
              comp["change_post_minus_pre"]["day_only"]]
    for group in groups:
        for entry in group.values():
            assert entry["ci_low"] <= entry["diff"] <= entry["ci_high"]
            assert entry["bootstrap_se"] > 0
    for week in R["weekly_post"]:
        entry = week["diff_night_minus_day_only_day_orders_per_customer"]
        assert entry["ci_low"] <= entry["diff"] <= entry["ci_high"]


def test_weekly_sums_to_post_totals():
    for cohort in ("night_user", "day_only", "neither"):
        total = sum(w["cohorts"][cohort]["day_orders"]
                    for w in R["weekly_post"])
        assert total == R["metrics"]["post"][cohort]["day_orders"]
        for w in R["weekly_post"]:
            c = w["cohorts"][cohort]
            assert c["day_orders_per_cohort_customer"] == pytest.approx(
                c["day_orders"] / c["customers"])
    starts = [w["week_start"] for w in R["weekly_post"]]
    assert starts[0] == "2026-09-28" and starts[-1] == "2026-11-16"


def test_bootstrap_helpers_reproducible():
    data = np.column_stack([np.arange(50.0), np.ones(50)])
    a = _bootstrap_sums(data, 200, np.random.default_rng(42))
    b = _bootstrap_sums(data, 200, np.random.default_rng(42))
    assert np.array_equal(a, b)
    assert np.all(a[:, 1] == 50)  # resample size preserved
    out = _summarise_diff(1.0, np.linspace(0, 2, 101))
    assert out["ci_low"] < 1.0 < out["ci_high"]


def test_experiment_spillover_reconciles_and_matches_source():
    spill = R["experiment_spillover"]
    for key in ("day_orders_per_assigned", "day_contribution_per_assigned",
                "total_var_contribution_per_assigned"):
        for field in ("diff", "ci_low", "ci_high", "p_value"):
            assert spill[key][field] == pytest.approx(
                E["metrics"][key][field], abs=1e-12)
    # headline values quoted in the task brief (approx, tests only)
    assert spill["day_orders_per_assigned"]["diff"] == pytest.approx(
        0.033, abs=0.001)
    assert spill["day_orders_per_assigned"]["p_value"] == pytest.approx(
        0.275, abs=0.001)
    assert spill["day_contribution_per_assigned"]["diff"] == pytest.approx(
        5.01, abs=0.01)
    assert spill["day_contribution_per_assigned"]["ci_low"] == \
        pytest.approx(-1.07, abs=0.01)
    assert spill["day_contribution_per_assigned"]["ci_high"] == \
        pytest.approx(11.09, abs=0.01)
    assert spill["total_var_contribution_per_assigned"]["diff"] == \
        pytest.approx(-7.47, abs=0.01)
    assert spill["total_var_contribution_per_assigned"]["p_value_holm"] == \
        pytest.approx(0.102, abs=0.001)
    assert spill["decomposition_check"]["abs_difference"] < 1e-9
    recon = spill["reconciliation_with_cohort_totals"]
    assert recon["post_day_orders_cohorts"] == \
        recon["post_day_orders_experiment_groups"]
    assert recon["day_contribution_abs_difference"] < 1e-4


def test_no_hardcoded_experiment_results_in_code():
    banned = ["0.0326", "5.0123", "-7.465", "0.27517", "8968", "28612"]
    for rel in ("sql/05_customer_behaviour.sql", "src/customer_behaviour.py"):
        text = (ROOT / rel).read_text()
        for b in banned:
            assert b not in text, f"{b} hardcoded in {rel}"


def test_sql_file_executable_with_query_markers():
    import duckdb
    text = (ROOT / "sql/05_customer_behaviour.sql").read_text()
    markers = [line for line in text.splitlines()
               if line.startswith("-- @query ")]
    assert len(markers) >= 5
    con = duckdb.connect()
    con.execute(f"SET file_search_path='{ROOT}'")
    con.execute((ROOT / "sql/01_analytical_views.sql").read_text())
    con.execute(text)  # views + every @query SELECT must run
    counts = con.execute(
        "SELECT cohort, COUNT(*) FROM cb_cohorts GROUP BY cohort").fetchall()
    assert sum(n for _, n in counts) == 42000
    con.close()


def test_dashboard_extract_matches_headline_numbers():
    for cohort in ("night_user", "day_only", "neither"):
        assert D["cohorts"][cohort]["customers"] == \
            R["cohorts"][cohort]["customers"]
    assert D["comparisons"]["diff_in_diff"][
        "day_orders_per_customer"]["diff"] == pytest.approx(
        R["comparisons"]["diff_in_diff"]["day_orders_per_customer"]["diff"],
        abs=1e-6)
    assert len(D["weekly_post"]) == 8
    assert D["experiment_spillover"]["day_orders_per_assigned"]["diff"] == \
        pytest.approx(
            R["experiment_spillover"]["day_orders_per_assigned"]["diff"],
            abs=1e-6)
    assert D["headline_bullets"] == R["interpretation"]["headline_bullets"]


def test_notebook_exists_and_is_executed():
    nb = json.loads(
        (ROOT / "notebooks/05_customer_behaviour.ipynb").read_text())
    code = [c for c in nb["cells"] if c["cell_type"] == "code"]
    assert code and all(c.get("execution_count") is not None for c in code)
    assert all(c.get("outputs") for c in code)
    text = json.dumps(nb).lower()
    assert "selection bias" in text
    assert "not causal" in text
