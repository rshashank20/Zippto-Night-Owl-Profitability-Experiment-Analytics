"""Bonus 2 tests: forecast structure, backtest integrity, metric formulas."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import demand_forecast as F  # noqa: E402

HISTORY = F.load_history()
RESULTS = pd.read_csv(ROOT / "reports/forecast_results.csv")
VALIDATION = pd.read_csv(ROOT / "reports/forecast_validation.csv")
REPORT = json.loads((ROOT / "reports/forecast_results.json").read_text())
DASHBOARD = json.loads((ROOT / "dashboard/data/forecast.json").read_text())


def test_history_is_56_complete_nights():
    assert len(HISTORY) == 56
    assert HISTORY.index[0] == pd.Timestamp("2026-09-28")
    assert HISTORY.index[-1] == pd.Timestamp("2026-11-22")
    assert (np.diff(HISTORY.index.values)
            == np.timedelta64(1, "D")).all()
    assert list(HISTORY.columns) == F.CITIES
    assert (HISTORY.values > 0).all()
    # total matches an independent count of the source parquet
    df = pd.read_parquet(ROOT / "data/processed/clean_orders.parquet")
    n = int(((df.status == "DELIVERED") & df.is_night
             & df.since_launch).sum())
    assert HISTORY.values.sum() == n


def test_forecast_dates_exact_28_days():
    daily = RESULTS[RESULTS.granularity == "daily"]
    expected = [str(d.date()) for d in
                pd.date_range("2026-11-23", "2026-12-20", freq="D")]
    assert len(expected) == 28
    for city in F.CITIES + ["Overall"]:
        dates = sorted(daily[daily.city == city].period_start)
        assert dates == expected, city
    weekly = RESULTS[RESULTS.granularity == "weekly"]
    for city in F.CITIES + ["Overall"]:
        starts = sorted(weekly[weekly.city == city].period_start)
        assert starts == ["2026-11-23", "2026-11-30",
                          "2026-12-07", "2026-12-14"], city


def test_city_forecasts_sum_to_overall():
    for gran in ("daily", "weekly"):
        sub = RESULTS[RESULTS.granularity == gran]
        pivot = sub.pivot_table(index="period_start", columns="city",
                                values="forecast_orders", aggfunc="sum")
        city_sum = pivot[F.CITIES].sum(axis=1)
        assert np.allclose(city_sum, pivot["Overall"], atol=1e-4), gran


def test_prediction_interval_ordering_and_widening():
    r = RESULTS
    assert (r.pi95_low <= r.pi80_low + 1e-9).all()
    assert (r.pi80_low <= r.forecast_orders + 1e-9).all()
    assert (r.forecast_orders <= r.pi80_high + 1e-9).all()
    assert (r.pi80_high <= r.pi95_high + 1e-9).all()
    assert (r.pi95_low >= 0).all()
    weekly = r[r.granularity == "weekly"]
    for city in F.CITIES + ["Overall"]:
        widths = (weekly[weekly.city == city].sort_values("week")
                  .eval("pi80_high - pi80_low").values)
        assert (np.diff(widths) > 0).all(), city  # widen with horizon


def test_backtest_no_leakage():
    dates = HISTORY.index
    for end in F.BACKTEST_ORIGINS:
        train, test = dates[:end], dates[end:end + F.BACKTEST_HORIZON]
        assert train.max() < test.min()
        assert len(test) == 7
    # predictions at an origin depend only on pre-origin data: refitting on
    # the truncated series reproduces the pooled backtest predictions, and
    # corrupting post-origin values cannot change them
    _, pooled, _ = F.backtest(HISTORY)
    city, model, end = "Bengaluru", "ses", 35
    y = HISTORY[city].values.astype(float)
    pred, _ = F.forecast_model(model, y[:end], dates[:end], 7)
    assert np.allclose(pred, pooled[(city, model)][1][7:14])
    corrupted = y.copy()
    corrupted[end:] = 99999.0
    pred2, _ = F.forecast_model(model, corrupted[:end], dates[:end], 7)
    assert np.allclose(pred, pred2)
    # pooled actuals are exactly the held-out slices, in origin order
    expected_actual = np.concatenate(
        [y[e:e + 7] for e in F.BACKTEST_ORIGINS])
    assert np.allclose(pooled[(city, model)][0], expected_actual)


def test_metrics_formulas():
    m = F.metrics([100, 200, 300], [110, 190, 300])
    assert m["n_forecast_days"] == 3
    assert np.isclose(m["mae"], 20 / 3)
    assert np.isclose(m["rmse"], np.sqrt(200 / 3))
    assert np.isclose(m["wape_pct"], 20 / 600 * 100)
    assert np.isclose(m["bias_orders"], 0.0)
    m2 = F.metrics([100, 100], [120, 120])
    assert np.isclose(m2["bias_orders"], 20.0)
    assert np.isclose(m2["bias_pct"], 20.0)
    assert np.isclose(m2["wape_pct"], 20.0)


def test_model_formulas():
    y = np.arange(1.0, 29.0)
    assert np.allclose(F.fc_historical_average(y, 3), [14.5] * 3)
    assert np.allclose(F.fc_seasonal_naive(y, 9),
                       [22, 23, 24, 25, 26, 27, 28, 22, 23])
    assert np.allclose(F.fc_ses(y, 2, alpha=1.0), [28.0, 28.0])
    # DOW regression recovers a known trend + weekday pattern
    dates = pd.date_range("2026-09-28", periods=56)  # starts Monday
    t = np.arange(56)
    dow_effect = np.array([0, 5, -3, 2, 10, 20, 15], dtype=float)
    y2 = 100 + 0.5 * t + dow_effect[dates.day_of_week.values]
    pred = F.fc_dow_regression(y2, dates, 7)
    future = pd.date_range(dates[-1] + pd.Timedelta(days=1), periods=7)
    expected = 100 + 0.5 * np.arange(56, 63) \
        + dow_effect[future.day_of_week.values]
    assert np.allclose(pred, expected, atol=1e-6)


def test_selection_is_min_wape_per_city():
    for city in F.CITIES:
        sub = VALIDATION[VALIDATION.city == city]
        assert len(sub) == len(F.MODELS)
        assert (sub.n_forecast_days == 28).all()
        chosen = sub[sub.selected_for_city == True]  # noqa: E712
        assert len(chosen) == 1
        assert chosen.wape_pct.iloc[0] == sub.wape_pct.min()
        assert REPORT["selected_models"][city]["model"] \
            == chosen.model.iloc[0]
    # overall comparison rows exist for both aggregation approaches
    assert set(VALIDATION.scope) == {"city", "overall_bottom_up",
                                     "overall_direct"}


def test_business_translation_arithmetic():
    econ = F.load_unit_economics()
    assert np.isclose(econ["Overall"]["fixed_cost_per_store_night"],
                      2300.0, atol=1e-6)
    assert np.isclose(
        econ["Overall"]["break_even_orders_per_store_night"], 47.22,
        atol=0.01)
    weekly = RESULTS[RESULTS.granularity == "weekly"]
    for r in weekly.itertuples():
        stores = 16 if r.city == "Overall" else 4
        assert np.isclose(r.orders_per_store_night,
                          r.forecast_orders / (stores * 7), atol=1e-4)
        e = econ[r.city]
        expected = (r.forecast_orders
                    * e["variable_contribution_per_order"]
                    - e["fixed_cost_per_store_night"] * stores * 7)
        assert np.isclose(r.projected_contribution_inr, expected, atol=0.01)
        assert np.isclose(r.gap_orders_per_store_night,
                          r.orders_per_store_night
                          - r.break_even_orders_per_store_night, atol=1e-4)


def test_scenarios_ordered_and_waiver_sensitivity():
    scen = pd.DataFrame(REPORT["scenarios"])
    for (_, _), sub in scen.groupby(["city", "period"]):
        s = sub.set_index("scenario")
        assert s.loc["pessimistic", "orders"] \
            < s.loc["baseline", "orders"] \
            < s.loc["optimistic", "orders"]
        assert s.loc["pessimistic", "projected_contribution_inr"] \
            < s.loc["baseline", "projected_contribution_inr"] \
            < s.loc["optimistic", "projected_contribution_inr"]
    w = REPORT["waiver_sensitivity"]
    assert w["if_waiver_removed_for_all"]["demand_change_pct"] < 0
    assert w["if_waiver_extended_to_all"]["demand_change_pct"] > 0
    baseline = scen[(scen.city == "Overall")
                    & (scen.period == "4-week total")
                    & (scen.scenario == "baseline")].orders.iloc[0]
    assert w["if_waiver_removed_for_all"]["implied_4wk_orders"] < baseline
    assert w["if_waiver_extended_to_all"]["implied_4wk_orders"] > baseline


def test_dashboard_json_structure():
    assert len(DASHBOARD["history"]["dates"]) == 56
    assert len(DASHBOARD["forecast_daily"]["dates"]) == 28
    hist = DASHBOARD["history"]["series"]
    for i in range(56):
        assert sum(hist[c][i] for c in F.CITIES) == hist["Overall"][i]
    fc = DASHBOARD["forecast_daily"]["series"]
    for c in F.CITIES + ["Overall"]:
        assert len(fc[c]["point"]) == 28
        assert all(lo <= p <= hi for lo, p, hi in
                   zip(fc[c]["lo80"], fc[c]["point"], fc[c]["hi80"]))
    for i in range(28):
        assert abs(sum(fc[c]["point"][i] for c in F.CITIES)
                   - fc["Overall"]["point"][i]) < 0.5  # rounding only
    assert len(DASHBOARD["forecast_weekly"]) == 20
    assert len(DASHBOARD["validation"]) == len(VALIDATION)
