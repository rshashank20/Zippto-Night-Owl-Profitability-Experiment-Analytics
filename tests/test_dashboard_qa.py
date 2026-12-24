"""Functional dashboard QA: simulator, filters, empty, drill-down."""
import glob
import sys
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "dashboard"))
from metrics import (observed_orders_per_store_night,  # noqa: E402
                     simulate_contribution, simulator_defaults)


def load_extract():
    df = pd.concat([pd.read_csv(f) for f in sorted(
        glob.glob(str(ROOT / "dashboard/data/orders_since_launch_part*.csv")))],
        ignore_index=True)
    df["contribution"] = (df.net_revenue - df.rider_cost - 7
                          - df.allocated_store_cost)
    return df


def run_app(state=None):
    at = AppTest.from_file(str(ROOT / "dashboard/app.py"),
                           default_timeout=120)
    for k, v in (state or {}).items():
        at.session_state[k] = v
    at.run()
    assert not at.exception, [str(e.value) for e in at.exception]
    return at


def test_extract_has_actual_discount_and_fee():
    df = load_extract()
    assert {"discount", "delivery_fee"} <= set(df.columns)
    night = df[df.band == 1]
    assert night.discount.mean() == pytest.approx(10.84, abs=0.05)
    assert night.delivery_fee.mean() == pytest.approx(11.58, abs=0.05)
    # net revenue identity holds per order (2dp extract rounding)
    resid = (0.22 * (df.gmv - df.discount) + df.delivery_fee
             - df.net_revenue).abs()
    assert resid.max() < 0.02


def test_simulator_defaults_reconcile_observed_margin():
    df = load_extract()
    night = df[df.band == 1]
    d = simulator_defaults(night, 56, 16)
    assert d["sim_orders"] == pytest.approx(32.75, abs=0.05)
    contrib, be = simulate_contribution(
        d["sim_aov"], d["sim_discount"], d["sim_fee"], d["sim_rider"],
        d["sim_orders"], d["sim_fixed"])
    assert contrib == pytest.approx(night.contribution.mean(), abs=0.05)
    assert contrib == pytest.approx(-21.52, abs=0.05)
    assert be == pytest.approx(47.2, abs=0.3)


def test_orders_per_store_night_dynamic_scope():
    # Bengaluru only: 4 stores; 2-week scope: 14 calendar nights.
    assert observed_orders_per_store_night(1400, 14, 4) == 25.0
    assert observed_orders_per_store_night(29343, 56, 16) == \
        pytest.approx(32.75, abs=0.01)
    assert observed_orders_per_store_night(100, 0, 16) == 0.0


def test_simulator_reset_callback():
    at = run_app()
    assert at.session_state["sim_orders"] == pytest.approx(32.75, abs=0.1)
    at.session_state["sim_aov"] = 999.0
    at.run()
    assert not at.exception
    btn = [b for b in at.button
           if b.label == "Reset simulator to observed baseline"][0]
    btn.click().run()
    assert not at.exception
    assert at.session_state["sim_aov"] == pytest.approx(475.08, abs=0.5)


def test_combined_filters():
    at = run_app({"flt_cities": ["Bengaluru", "Mumbai"],
                  "flt_bands": ["night"],
                  "flt_groups": ["control"],
                  "flt_weeks": (0, 3)})
    # simulator scope = selected cities/weeks: 4 weeks, 8 stores
    df = load_extract()
    df["city_name"] = df.city.map({0: "Bengaluru", 1: "Gurugram",
                                   2: "Hyderabad", 3: "Mumbai"})
    df["week"] = (pd.Timestamp("2026-09-28")
                  + pd.to_timedelta(df.date_offset, unit="D"))
    df["week"] = df.week - pd.to_timedelta(df.week.dt.day_of_week, unit="D")
    weeks = sorted(df.week.unique())
    sel = df[(df.city_name.isin(["Bengaluru", "Mumbai"])) & (df.band == 1)
             & (df.week >= weeks[0]) & (df.week <= weeks[3])]
    expected = len(sel) / (28 * 8)
    assert at.session_state["sim_orders"] == pytest.approx(expected, abs=0.05)


def test_empty_selection_graceful():
    at = run_app({"flt_cities": []})
    assert any("No orders match" in w.value for w in at.warning)


def test_store_drilldown():
    at = run_app()
    store_ms = [m for m in at.multiselect if m.label == "Store"][0]
    assert len(store_ms.options) >= 16
    store_ms.set_value(store_ms.options[:2]).run()
    assert not at.exception
