"""Experiment tab extract: fidelity to Module 4 + wording traps."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from build_dashboard_experiment_extract import build  # noqa: E402


def _source():
    return json.loads(
        (ROOT / "reports" / "experiment_results.json").read_text())


def _extract():
    return json.loads(
        (ROOT / "dashboard" / "data"
         / "experiment_results.json").read_text())


def test_extract_reproduces_module4_headlines():
    src, ext = _source(), _extract()
    for key, metric in ext["metrics"].items():
        for field, value in metric.items():
            assert value == src["metrics"][key].get(field), (key, field)
    primary = ext["metrics"]["night_var_contribution_per_assigned"]
    assert round(primary["diff"], 2) == -12.48
    assert round(primary["ci_low"], 2) == -14.16
    assert round(primary["ci_high"], 2) == -10.80
    combined = ext["metrics"]["total_var_contribution_per_assigned"]
    assert round(combined["diff"], 2) == -7.47
    assert round(combined["p_value_holm"], 3) == 0.102
    assert combined["significant_05_holm"] is False
    assert len(ext["weekly"]) == 8
    assert ext["weekly"][0]["freq_relative_lift"] > 0.36
    assert abs(ext["weekly"][-1]["freq_relative_lift"]) < 0.01
    econ = ext["economics_per_1000_assigned"]
    assert round(econ["breakeven_incremental_lift_pct"]) == 67
    assert round(econ["actual_lift_pct"], 1) == 14.9


def test_extract_regeneration_is_reproducible(tmp_path):
    target = tmp_path / "experiment_results.json"
    build(target=target)
    assert json.loads(target.read_text()) == _extract()


def test_dashboard_wording_traps_absent():
    app = (ROOT / "dashboard" / "app.py").read_text().lower()
    assert "pre-declared" not in app
    assert "no daytime offset" not in app
    assert "selected primary outcome" in app
    assert "positive but uncertain" in app
    assert "indistinguishable from" in app
    assert "not significant after" in app


def test_no_hardcoded_headlines_in_app():
    app = (ROOT / "dashboard" / "app.py").read_text()
    for literal in ("12.48", "14.85", "0.7467", "0.6501", "46,571",
                    "12,477"):
        assert literal not in app, literal


def test_store_extract_and_city_reconciliation():
    import glob

    import pandas as pd
    parts = sorted(glob.glob(str(
        ROOT / "dashboard/data/orders_since_launch_part*.csv")))
    df = pd.concat([pd.read_csv(p) for p in parts], ignore_index=True)
    assert len(df) == 173726
    assert df.store_id.notna().all()
    assert df.store_id.nunique() == 28
    df["contribution"] = (df.net_revenue - df.rider_cost - 7
                          - df.allocated_store_cost)
    night = df[df.band == 1]
    assert round(night.contribution.mean(), 2) == -21.52
    city_map = {0: "Bengaluru", 1: "Gurugram", 2: "Hyderabad",
                3: "Mumbai"}
    by_city = night.groupby(df.city.map(city_map)).contribution.mean()
    assert round(by_city["Hyderabad"], 2) == -52.14
    assert round(by_city["Bengaluru"], 2) == -1.77


def test_methodology_extract():
    meth = json.loads(
        (ROOT / "dashboard/data/methodology.json").read_text())
    assert len(meth["questions"]) == 12
    assert all("```sql" in q["body_markdown"]
               for q in meth["questions"])
    rec = meth["data_quality"]["final"]["row_reconciliation"]
    assert rec["balances"] is True
    assert rec["raw_rows"] - rec["minus_duplicate_rows"] \
        - rec["minus_test_rows"] == rec["equals_final_rows"]
