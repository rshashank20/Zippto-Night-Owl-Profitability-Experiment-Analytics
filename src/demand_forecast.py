"""Bonus 2: four-week night-demand forecast (23 Nov - 20 Dec 2026).

SELECTION RULE (stated before any results are computed): for each city, the
forecasting model is the candidate with the lowest out-of-sample WAPE in the
chronological rolling-origin backtest described below. No model is hand-picked
per city after seeing the forecast. The overall forecast is the sum of the
four selected city forecasts (bottom-up), so city forecasts sum to the
overall forecast exactly; a direct overall model is evaluated in the backtest
only as a comparison.

Data: DELIVERED, is_night, since_launch orders from
data/processed/clean_orders.parquet, counted per calendar date (date_ist) and
city_clean. History is 2026-09-28..2026-11-22 = 56 nights. Forecast horizon
is the next 28 nights, grouped into four 7-night weeks.

Candidate models (all implemented manually with numpy/pandas; no
sklearn/statsmodels):
  1. historical_average - flat at the training-window mean.
  2. seasonal_naive     - same weekday last week, i.e. the last observed
                          7 nights repeated for every forecast week.
  3. ses                - simple exponential smoothing; flat at the final
                          smoothed level. Alpha is chosen by grid search
                          (0.05..0.95) on an INNER rolling-origin backtest
                          inside the training window only (origins 14 and 7
                          days before the training end, each forecasting 7
                          days, minimising WAPE), so tuning never sees the
                          outer test window.
  4. holt               - Holt linear-trend exponential smoothing, alpha and
                          beta chosen by the same inner backtest grid. Included
                          because history trends down; whether trend
                          extrapolation helps or hurts is decided by the
                          outer backtest, not assumed.
  5. dow_regression     - OLS (numpy lstsq) on intercept + linear trend
                          (days since history start) + day-of-week dummies
                          (Monday baseline). The trend term is included
                          because weekly night orders fell over the 56 nights;
                          the backtest judges the extrapolation.

Backtest: rolling origin, strictly chronological. Origins at training ends
day 28, 35, 42, 49 (i.e. train on the first 28/35/42/49 nights, forecast the
next 7). Every model is refit (and SES/Holt re-tuned) at each origin using
only data before the origin: train dates < test dates, no leakage. Metrics
per model per city, plus overall bottom-up (sum of same-model city forecasts)
and overall direct: MAE, RMSE, WAPE = sum|error|/sum(actual), and bias =
mean(forecast - actual) in orders and % of mean actual. 28 forecast days per
model/city. The 7-day backtest horizon matches the weekly planning unit; the
28-day forecast extrapolates the same models, which the intervals allow for.

Prediction intervals: approximate, heuristic and residual-based; nominal 80%/95% levels whose coverage has not been empirically validated. sigma = RMSE of the selected model's
backtest errors for that city (28 errors, horizons 1-7). Interval for horizon
h is point +/- z * sigma * sqrt(ceil(h/7)), z from the normal distribution
(80%: 1.282, 95%: 1.960), floored at zero. The sqrt(week) widening is an
explicit assumption: backtest errors only observe horizons up to 7 days, and
level/trend uncertainty accumulates over the 4 forecast weeks roughly like a
random walk. Intervals are centred on the point forecast; backtest bias is
reported separately and not used to shift the point forecast. Overall daily
bounds are sums of city bounds (perfectly correlated city errors,
conservative). Weekly bounds are NOT sums of daily bounds - that would
double-count correlation; instead sigma_week is calibrated directly on
backtest weekly-total errors of the selected model (4 origins), floored at
the independent-days value sigma*sqrt(7), then widened by sqrt(week number)
for forecast weeks 2-4. Overall sigma_week likewise comes from the selected
bottom-up weekly-total errors.

Business translation: 4 stores per city, 16 total. Variable contribution per
order (net revenue - rider - packaging, before store cost), break-even
orders/store-night and the implied fixed store cost per store-night are read
from reports/unit_economics_counts.json (break_even section), never
hardcoded. Projected contribution = forecast orders x variable contribution
per order - fixed cost x stores x nights, i.e. unit economics unchanged.

Scenarios (conditional, not guaranteed): baseline = point forecast,
pessimistic = nominal-80% heuristic interval lower bound, optimistic = nominal-80% heuristic interval upper
bound, each with its projected contribution under unchanged unit economics.

Caveat / waiver sensitivity: history mixes both experiment arms (free night
delivery vs Rs 25 fee). The experiment found +14.85% night orders per
assigned customer under the waiver (reports/experiment_results.json). If the
waiver were removed for everyone, demand would fall relative to this mixed
history; if extended to everyone it would rise. The module quantifies that
rough sensitivity from the assigned-arm shares, labelled as an assumption
(effect persists, no spillovers, assigned mix approximates order mix). The
headline forecast itself assumes the current mixed regime continues.
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
CITIES = ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]
STORES_PER_CITY = 4
HISTORY_START = pd.Timestamp("2026-09-28")
HISTORY_END = pd.Timestamp("2026-11-22")
FORECAST_START = pd.Timestamp("2026-11-23")
HORIZON = 28
BACKTEST_ORIGINS = [28, 35, 42, 49]  # training-window lengths (nights)
BACKTEST_HORIZON = 7
MODELS = ["historical_average", "seasonal_naive", "ses", "holt",
          "dow_regression"]
ALPHA_GRID = np.round(np.arange(0.05, 1.0, 0.05), 2)


# ---------------------------------------------------------------- data ----
def load_history(path=None):
    """Daily delivered night orders per city, 56 nights, reindexed complete."""
    path = path or ROOT / "data/processed/clean_orders.parquet"
    df = pd.read_parquet(path)
    f = df[(df["status"] == "DELIVERED") & df["is_night"]
           & df["since_launch"]].copy()
    f["date"] = pd.to_datetime(f["date_ist"])
    daily = (f.groupby(["date", "city_clean"]).size()
               .unstack(fill_value=0).reindex(columns=CITIES, fill_value=0))
    full = pd.date_range(HISTORY_START, HISTORY_END, freq="D")
    daily = daily.reindex(full, fill_value=0)
    daily.index.name = "date"
    assert len(daily) == 56, f"expected 56 history nights, got {len(daily)}"
    return daily


# -------------------------------------------------------------- models ----
def fc_historical_average(y, h):
    return np.repeat(float(np.mean(y)), h)


def fc_seasonal_naive(y, h):
    """Same weekday last week: repeat the last observed 7 nights."""
    last_week = np.asarray(y[-7:], dtype=float)
    return last_week[np.arange(h) % 7]


def fc_ses(y, h, alpha):
    level = float(y[0])
    for v in y[1:]:
        level = alpha * v + (1 - alpha) * level
    return np.repeat(level, h)


def fc_holt(y, h, alpha, beta):
    level, trend = float(y[0]), float(y[1] - y[0])
    for v in y[1:]:
        new_level = alpha * v + (1 - alpha) * (level + trend)
        trend = beta * (new_level - level) + (1 - beta) * trend
        level = new_level
    return level + trend * np.arange(1, h + 1)


def _dow_design(dates, t):
    cols = [np.ones(len(dates)), np.asarray(t, dtype=float)]
    dow = np.asarray(dates.day_of_week)
    cols += [(dow == d).astype(float) for d in range(1, 7)]  # Mon baseline
    return np.column_stack(cols)


def fc_dow_regression(y, train_dates, h):
    """OLS intercept + linear trend + day-of-week dummies (numpy lstsq)."""
    x = _dow_design(train_dates, np.arange(len(y)))
    beta, *_ = np.linalg.lstsq(x, np.asarray(y, dtype=float), rcond=None)
    future = pd.date_range(train_dates[-1] + pd.Timedelta(days=1), periods=h)
    x_f = _dow_design(future, np.arange(len(y), len(y) + h))
    return x_f @ beta


def tune_es(y, kind):
    """Choose SES/Holt smoothing params by INNER rolling-origin backtest.

    Inner origins end 14 and 7 days before the training end; each forecasts
    7 days. Only data inside y is used, so tuning cannot leak the outer
    backtest window. Returns (alpha, beta or None).
    """
    y = np.asarray(y, dtype=float)
    betas = ALPHA_GRID if kind == "holt" else [None]
    best = None
    for alpha in ALPHA_GRID:
        for beta in betas:
            abs_err = actual = 0.0
            for end in (len(y) - 14, len(y) - 7):
                pred = (fc_ses(y[:end], 7, alpha) if kind == "ses"
                        else fc_holt(y[:end], 7, alpha, beta))
                abs_err += np.abs(pred - y[end:end + 7]).sum()
                actual += y[end:end + 7].sum()
            wape = abs_err / actual
            if best is None or wape < best[0]:
                best = (wape, float(alpha), None if beta is None else float(beta))
    return best[1], best[2]


def forecast_model(model, y, train_dates, h):
    """Forecast h steps; returns (predictions, params dict)."""
    y = np.asarray(y, dtype=float)
    if model == "historical_average":
        return fc_historical_average(y, h), {}
    if model == "seasonal_naive":
        return fc_seasonal_naive(y, h), {}
    if model == "ses":
        alpha, _ = tune_es(y, "ses")
        return fc_ses(y, h, alpha), {"alpha": alpha}
    if model == "holt":
        alpha, beta = tune_es(y, "holt")
        return fc_holt(y, h, alpha, beta), {"alpha": alpha, "beta": beta}
    if model == "dow_regression":
        return fc_dow_regression(y, train_dates, h), {}
    raise ValueError(model)


# ------------------------------------------------------------ backtest ----
def metrics(actual, pred):
    actual, pred = np.asarray(actual, float), np.asarray(pred, float)
    err = pred - actual
    return {
        "n_forecast_days": int(len(actual)),
        "mae": float(np.abs(err).mean()),
        "rmse": float(np.sqrt((err ** 2).mean())),
        "wape_pct": float(np.abs(err).sum() / actual.sum() * 100),
        "bias_orders": float(err.mean()),
        "bias_pct": float(err.mean() / actual.mean() * 100),
    }


def backtest(history):
    """Rolling-origin backtest. Returns (validation_df, errors dict).

    errors[(scope, model)] = (actual, pred) arrays pooled over origins.
    scope is a city, 'Overall (bottom-up)' or 'Overall (direct)'.
    """
    dates = history.index
    overall = history.sum(axis=1).values.astype(float)
    pooled = {}
    for city in CITIES:
        y = history[city].values.astype(float)
        for model in MODELS:
            acts, preds = [], []
            for end in BACKTEST_ORIGINS:
                assert dates[end - 1] < dates[end]  # train strictly < test
                pred, _ = forecast_model(model, y[:end], dates[:end],
                                         BACKTEST_HORIZON)
                acts.append(y[end:end + BACKTEST_HORIZON])
                preds.append(pred)
            pooled[(city, model)] = (np.concatenate(acts),
                                     np.concatenate(preds))
    for model in MODELS:  # direct overall model, comparison only
        acts, preds = [], []
        for end in BACKTEST_ORIGINS:
            pred, _ = forecast_model(model, overall[:end], dates[:end],
                                     BACKTEST_HORIZON)
            acts.append(overall[end:end + BACKTEST_HORIZON])
            preds.append(pred)
        pooled[("Overall (direct)", model)] = (np.concatenate(acts),
                                               np.concatenate(preds))
        # bottom-up: sum of same-model city forecasts
        bu_pred = sum(pooled[(c, model)][1] for c in CITIES)
        pooled[("Overall (bottom-up)", model)] = (pooled[("Overall (direct)",
                                                         model)][0], bu_pred)

    rows = []
    for (scope, model), (act, pred) in pooled.items():
        row = {"scope": ("city" if scope in CITIES else
                         "overall_bottom_up" if "bottom-up" in scope
                         else "overall_direct"),
               "city": scope, "model": model, **metrics(act, pred)}
        rows.append(row)
    val = pd.DataFrame(rows)
    # selection rule: lowest backtest WAPE per city
    selected = {}
    for city in CITIES:
        sub = val[val.city == city]
        selected[city] = sub.loc[sub.wape_pct.idxmin(), "model"]
    val["selected_for_city"] = [
        bool(r.city in CITIES and selected[r.city] == r.model)
        for r in val.itertuples()]
    # final smoothing params (tuned on full history) for transparency
    final_params = {}
    for city in CITIES + ["Overall"]:
        y = (overall if city == "Overall"
             else history[city].values.astype(float))
        for model in ("ses", "holt"):
            _, params = forecast_model(model, y, dates, 1)
            final_params[(city, model)] = params
    val["final_alpha"] = [final_params.get(
        (r.city if r.city in CITIES else "Overall", r.model), {}).get("alpha")
        for r in val.itertuples()]
    val["final_beta"] = [final_params.get(
        (r.city if r.city in CITIES else "Overall", r.model), {}).get("beta")
        for r in val.itertuples()]
    order = {c: i for i, c in enumerate(
        CITIES + ["Overall (bottom-up)", "Overall (direct)"])}
    val = (val.assign(_o=val.city.map(order))
              .sort_values(["_o", "wape_pct"]).drop(columns="_o")
              .reset_index(drop=True))
    return val, pooled, selected


# ------------------------------------------------------ forecast + PI -----
def prediction_intervals(point, sigma):
    """Approximate heuristic residual-based intervals (nominal 80/95%, coverage not empirically validated), widening sqrt(ceil(h/7))."""
    h = np.arange(1, len(point) + 1)
    scale = np.sqrt(np.ceil(h / 7))
    out = {}
    for level in (80, 95):
        z = stats.norm.ppf(0.5 + level / 200)
        out[level] = (np.maximum(point - z * sigma * scale, 0.0),
                      point + z * sigma * scale)
    return out


def load_unit_economics():
    """Variable contribution/order, break-even, fixed cost from prior module."""
    counts = json.loads((ROOT / "reports/unit_economics_counts.json")
                        .read_text())
    econ = {}
    for row in counts["break_even"]:
        city = "Overall" if row["city"] == "ALL" else row["city"]
        var = row["pre_store_per_order"]  # net revenue - rider - packaging
        be = row["break_even_orders_per_store_night"]
        econ[city] = {"variable_contribution_per_order": var,
                      "break_even_orders_per_store_night": be,
                      "fixed_cost_per_store_night": be * var}
    return econ


def build_forecast(history, pooled, selected, econ):
    """Daily forecast per city + overall (sum of cities), with intervals."""
    dates = history.index
    future = pd.date_range(FORECAST_START, periods=HORIZON, freq="D")
    assert future[0] == dates[-1] + pd.Timedelta(days=1)
    daily = {}
    for city in CITIES:
        y = history[city].values.astype(float)
        point, params = forecast_model(selected[city], y, dates, HORIZON)
        act, pred = pooled[(city, selected[city])]
        sigma = float(np.sqrt(np.mean((pred - act) ** 2)))  # backtest RMSE
        weekly_err = (pred.reshape(-1, 7).sum(1) - act.reshape(-1, 7).sum(1))
        sigma_week = float(max(np.sqrt(np.mean(weekly_err ** 2)),
                               sigma * np.sqrt(7)))
        pi = prediction_intervals(point, sigma)
        daily[city] = {"model": selected[city], "params": params,
                       "sigma": sigma, "sigma_week": sigma_week,
                       "point": point,
                       "lo80": pi[80][0], "hi80": pi[80][1],
                       "lo95": pi[95][0], "hi95": pi[95][1]}
    act_all = sum(pooled[(c, selected[c])][0] for c in CITIES)
    pred_all = sum(pooled[(c, selected[c])][1] for c in CITIES)
    weekly_err_all = (pred_all.reshape(-1, 7).sum(1)
                      - act_all.reshape(-1, 7).sum(1))
    overall = {"model": "bottom_up_sum_of_cities", "params": {},
               "sigma": float(np.sqrt(sum(daily[c]["sigma"] ** 2
                                          for c in CITIES))),
               "sigma_week": float(max(
                   np.sqrt(np.mean(weekly_err_all ** 2)),
                   np.sqrt(sum(daily[c]["sigma_week"] ** 2 for c in CITIES))))}
    for key in ("point", "lo80", "hi80", "lo95", "hi95"):
        overall[key] = sum(daily[c][key] for c in CITIES)
    daily["Overall"] = overall

    rows = []
    for city in CITIES + ["Overall"]:
        d, e = daily[city], econ[city]
        stores = STORES_PER_CITY * (4 if city == "Overall" else 1)
        for i, date in enumerate(future):
            rows.append(_result_row(
                "daily", date, (i // 7) + 1, city, d["model"],
                d["point"][i], d["lo80"][i], d["hi80"][i],
                d["lo95"][i], d["hi95"][i], nights=1, stores=stores, e=e))
        for w in range(4):
            s = slice(w * 7, (w + 1) * 7)
            wk_point = d["point"][s].sum()
            wk_sigma = d["sigma_week"] * np.sqrt(w + 1)  # horizon widening
            bounds = {}
            for level in (80, 95):
                z = stats.norm.ppf(0.5 + level / 200)
                bounds[level] = (max(wk_point - z * wk_sigma, 0.0),
                                 wk_point + z * wk_sigma)
            rows.append(_result_row(
                "weekly", future[w * 7], w + 1, city, d["model"],
                wk_point, bounds[80][0], bounds[80][1],
                bounds[95][0], bounds[95][1], nights=7,
                stores=stores, e=e))
    results = pd.DataFrame(rows)
    return future, daily, results


def _result_row(granularity, start, week, city, model, point, lo80, hi80,
                lo95, hi95, nights, stores, e):
    per_store_night = point / (stores * nights)
    be = e["break_even_orders_per_store_night"]
    var = e["variable_contribution_per_order"]
    fixed = e["fixed_cost_per_store_night"]
    return {
        "granularity": granularity,
        "period_start": str(pd.Timestamp(start).date()),
        "week": week,
        "city": city,
        "model": model,
        "forecast_orders": float(point),
        "pi80_low": float(lo80), "pi80_high": float(hi80),
        "pi95_low": float(lo95), "pi95_high": float(hi95),
        "orders_per_store_night": float(per_store_night),
        "break_even_orders_per_store_night": float(be),
        "gap_orders_per_store_night": float(per_store_night - be),
        "gap_pct_of_break_even": float((per_store_night - be) / be * 100),
        "variable_contribution_per_order_inr": float(var),
        "projected_contribution_inr": float(point * var
                                             - fixed * stores * nights),
    }


def scenarios(results, econ):
    """Baseline / pessimistic (nominal-80% heuristic low) / optimistic (nominal-80% heuristic high), weekly+total."""
    out = []
    weekly = results[results.granularity == "weekly"]
    for city in CITIES + ["Overall"]:
        e = econ[city]
        stores = STORES_PER_CITY * (4 if city == "Overall" else 1)
        sub = weekly[weekly.city == city]
        periods = [(f"Week {int(r.week)}", r) for r in sub.itertuples()]
        periods.append(("4-week total", None))
        for label, r in periods:
            if r is None:
                orders = {k: sub[c].sum() for k, c in
                          [("pessimistic", "pi80_low"),
                           ("baseline", "forecast_orders"),
                           ("optimistic", "pi80_high")]}
                nights = 28
            else:
                orders = {"pessimistic": r.pi80_low,
                          "baseline": r.forecast_orders,
                          "optimistic": r.pi80_high}
                nights = 7
            for name, o in orders.items():
                out.append({
                    "city": city, "period": label, "scenario": name,
                    "orders": float(o),
                    "orders_per_store_night": float(o / (stores * nights)),
                    "projected_contribution_inr": float(
                        o * e["variable_contribution_per_order"]
                        - e["fixed_cost_per_store_night"] * stores * nights),
                })
    return out


def waiver_sensitivity(baseline_total_orders):
    """Rough demand sensitivity if the free-delivery waiver regime changes.

    History mixes treatment (waiver) and control (Rs 25 fee) customers.
    current ~ (1-s)*C + s*(1+lift)*C where s = treatment share of assigned
    customers, lift = +14.85% night orders per assigned. Removing the waiver
    for all scales demand by 1/((1-s)+s*(1+lift)); extending it to all by
    (1+lift)/((1-s)+s*(1+lift)). Assumption-laden: effect persists, no
    spillovers, assigned mix approximates order mix. Demand only - per-order
    economics would also change with the fee, so no contribution is claimed.
    """
    exp = json.loads((ROOT / "reports/experiment_results.json").read_text())
    lift = exp["metrics"]["night_orders_per_assigned"]["relative_lift"]
    s = (exp["design"]["assigned_treatment"]
         / exp["design"]["assigned_total"])
    mixed = (1 - s) + s * (1 + lift)
    return {
        "treatment_order_lift_pct": lift * 100,
        "treatment_share_of_assigned": s,
        "if_waiver_removed_for_all": {
            "demand_change_pct": (1 / mixed - 1) * 100,
            "implied_4wk_orders": baseline_total_orders / mixed},
        "if_waiver_extended_to_all": {
            "demand_change_pct": ((1 + lift) / mixed - 1) * 100,
            "implied_4wk_orders": baseline_total_orders * (1 + lift) / mixed},
        "assumptions": ("Experiment lift persists at scale; no spillovers; "
                        "assigned-arm mix approximates order mix; demand "
                        "sensitivity only, fee/contribution effects excluded."),
    }


# -------------------------------------------------------------- outputs ---
def _round(obj, nd=2):
    if isinstance(obj, dict):
        return {k: _round(v, nd) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_round(v, nd) for v in obj]
    if isinstance(obj, (float, np.floating)):
        return round(float(obj), nd)
    if isinstance(obj, (np.integer,)):
        return int(obj)
    return obj


def main():
    history = load_history()
    econ = load_unit_economics()
    val, pooled, selected = backtest(history)
    future, daily, results = build_forecast(history, pooled, selected, econ)
    scen = scenarios(results, econ)
    weekly = results[results.granularity == "weekly"]
    baseline_total = float(weekly[weekly.city == "Overall"]
                           .forecast_orders.sum())
    waiver = waiver_sensitivity(baseline_total)

    val_out = val.copy()
    for c in ("mae", "rmse", "wape_pct", "bias_orders", "bias_pct"):
        val_out[c] = val_out[c].round(4)
    val_out.to_csv(ROOT / "reports/forecast_validation.csv", index=False)
    results_out = results.copy()
    num = results_out.select_dtypes("number").columns
    results_out[num] = results_out[num].round(6)
    results_out.to_csv(ROOT / "reports/forecast_results.csv", index=False)

    report = {
        "meta": {
            "history_start": str(history.index[0].date()),
            "history_end": str(history.index[-1].date()),
            "history_nights": len(history),
            "history_total_night_orders": int(history.values.sum()),
            "forecast_start": str(future[0].date()),
            "forecast_end": str(future[-1].date()),
            "forecast_weeks": [
                f"{future[w*7].date()} to {future[w*7+6].date()}"
                for w in range(4)],
            "selection_rule": ("Lowest rolling-origin backtest WAPE per city "
                               "(stated in module docstring before results); "
                               "overall = sum of selected city forecasts."),
            "backtest": ("Rolling origin: train 28/35/42/49 nights, forecast "
                         "next 7, refit and re-tune at each origin; "
                         "train strictly before test."),
            "prediction_intervals": ("Residual-based: point +/- z * backtest "
                                     "RMSE of selected model * sqrt(ceil(h/7)); "
                                     "weekly bounds calibrated on backtest "
                                     "weekly-total errors, widened sqrt(week); "
                                     "overall daily bounds sum city bounds."),
            "regime_assumption": ("Current mixed experiment regime (waiver for "
                                  "treatment arm only) and unchanged unit "
                                  "economics continue."),
        },
        "history_daily_mean_orders": {
            **{c: float(history[c].mean()) for c in CITIES},
            "Overall": float(history.sum(axis=1).mean())},
        "selected_models": {
            c: {"model": selected[c], "params": daily[c]["params"],
                "backtest_rmse_sigma": daily[c]["sigma"],
                "backtest_sigma_week": daily[c]["sigma_week"],
                "backtest_wape_pct": float(val[(val.city == c)
                                               & val.selected_for_city]
                                           .wape_pct.iloc[0])}
            for c in CITIES},
        "unit_economics_used": econ,
        "validation": val.to_dict("records"),
        "forecast_weekly": weekly.to_dict("records"),
        "scenarios": scen,
        "waiver_sensitivity": waiver,
        "caveats": [
            "Only 56 nights of history; no festival/holiday, weather, "
            "marketing or competitor effects are modelled.",
            "Backtest observes 7-day horizons; weeks 2-4 extrapolate the "
            "same models and intervals widen by sqrt(week) as an assumption.",
            "Scenarios are conditional on the nominal-80% heuristic residual-based interval (coverage not empirically validated) and unchanged "
            "unit economics - not guarantees.",
            "History includes both experiment arms; changing the waiver "
            "regime changes demand (see waiver_sensitivity).",
            "Projected contribution holds variable contribution/order and "
            "fixed store cost at historical unit economics.",
        ],
    }
    (ROOT / "reports/forecast_results.json").write_text(
        json.dumps(_round(report, 4), indent=1))

    dashboard = {
        "meta": {k: report["meta"][k] for k in
                 ("history_start", "history_end", "forecast_start",
                  "forecast_end", "forecast_weeks", "selection_rule",
                  "regime_assumption")},
        "history": {
            "dates": [str(d.date()) for d in history.index],
            "series": {**{c: [int(v) for v in history[c]] for c in CITIES},
                       "Overall": [int(v) for v in history.sum(axis=1)]}},
        "forecast_daily": {
            "dates": [str(d.date()) for d in future],
            "series": {c: {"model": daily[c]["model"],
                           "point": [round(float(v), 1)
                                     for v in daily[c]["point"]],
                           "lo80": [round(float(v), 1)
                                    for v in daily[c]["lo80"]],
                           "hi80": [round(float(v), 1)
                                    for v in daily[c]["hi80"]],
                           "lo95": [round(float(v), 1)
                                    for v in daily[c]["lo95"]],
                           "hi95": [round(float(v), 1)
                                    for v in daily[c]["hi95"]]}
                       for c in CITIES + ["Overall"]}},
        "forecast_weekly": _round(weekly.to_dict("records"), 1),
        "validation": _round(val.to_dict("records"), 2),
        "selected_models": _round(report["selected_models"], 2),
        "scenarios": _round(scen, 1),
        "unit_economics": _round(econ, 2),
        "waiver_sensitivity": _round(waiver, 2),
        "caveats": report["caveats"],
    }
    (ROOT / "dashboard/data/forecast.json").write_text(
        json.dumps(dashboard, separators=(",", ":")))

    print("Selected models:", selected)
    print(val[val.scope == "city"].to_string(index=False))
    print(weekly[["period_start", "week", "city", "model", "forecast_orders",
                  "pi80_low", "pi80_high", "orders_per_store_night",
                  "break_even_orders_per_store_night",
                  "projected_contribution_inr"]].round(1).to_string(index=False))
    print("Waiver sensitivity:", json.dumps(_round(waiver, 2), indent=1))
    return history, val, selected, results, scen, waiver


if __name__ == "__main__":
    main()
