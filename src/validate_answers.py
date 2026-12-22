"""Independent Pandas validation of the DuckDB answers.

Recomputes every headline number from clean_orders.parquet with Pandas
(no shared SQL) and asserts agreement with reports/business_answers.json
and reports/unit_economics_counts.json within rounding tolerance.

Run from repo root after src/build_analytics.py:
    python src/validate_answers.py
"""

import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
TOL = 0.01


def pandas_answers():
    df = pd.read_parquet(ROOT / "data/processed/clean_orders.parquet")
    stores = pd.read_csv(ROOT / "data/raw/stores.csv")
    exp = pd.read_csv(ROOT / "data/raw/experiment_assignment.csv")
    delivered = df[df.status == "DELIVERED"].copy()
    refunds = (df[df.status == "REFUNDED"]
               .groupby("original_order_id")["gmv"].sum().rename("refund_gmv"))
    delivered = delivered.join(refunds, on="order_id")
    delivered["refund_gmv"] = delivered["refund_gmv"].fillna(0.0)
    delivered["net_gmv"] = delivered.gmv + delivered.refund_gmv
    sl = delivered[delivered.since_launch].copy()
    night, day = sl[sl.is_night], sl[~sl.is_night]

    rider = {h: (58.0 if h < 4 else 42.0 if h in (4, 5, 22, 23) else 34.0)
             for h in range(24)}
    sl["net_revenue"] = 0.22 * (sl.gmv - sl.discount) + sl.delivery_fee
    sl["pre_store"] = sl.net_revenue - sl.hour_ist.map(rider) - 7.0
    # Store-night allocation, calendar basis.
    n_stores = int(stores.night_enabled.sum())
    n_nights = (sl.created_at_ist.max().normalize()
                - pd.Timestamp("2026-09-28")).days + 1
    store_total = n_stores * n_nights * 2300.0
    night_sl, day_sl = sl[sl.is_night], sl[~sl.is_night]

    raw = pd.read_csv(ROOT / "data/raw/orders.csv",
                      usecols=["order_id", "created_at"], dtype=str)
    cust = night.groupby("customer_id").size()
    nc = night.groupby("customer_id").size().rename("night_orders")
    e = exp.join(nc, on="customer_id")
    e["night_orders"] = e["night_orders"].fillna(0)
    means = e.groupby("experiment_group")["night_orders"].mean()

    city_margin = {}
    for city, g in night_sl.groupby("city_clean"):
        city_margin[city] = (g.pre_store.sum()
                             - 4 * n_nights * 2300.0) / len(g)

    return {
        "Q1": len(delivered),
        "Q2_net_gmv_by_city": sl.groupby("city_clean")["net_gmv"].sum().to_dict(),
        "Q3_night_share_pct": 100 * len(night) / len(sl),
        "Q4_aov": {"night": night.gmv.mean(), "day": day.gmv.mean()},
        "Q5_on_time_pct": {
            "night": 100 * (night.delivered_minutes
                            <= night.promised_minutes).mean(),
            "day": 100 * (day.delivered_minutes
                          <= day.promised_minutes).mean()},
        "Q6_contribution_per_order": {
            "night": (night_sl.pre_store.sum() - store_total) / len(night_sl),
            "day": day_sl.pre_store.mean()},
        "Q7_worst_city": min(city_margin, key=city_margin.get),
        "Q7_city_margin": city_margin,
        "Q8_repeat_rate_pct": 100 * (cust >= 2).mean(),
        "Q9_refund_rate_pct": {
            "night": -100 * night.refund_gmv.sum() / night.gmv.sum(),
            "day": -100 * day.refund_gmv.sum() / day.gmv.sum()},
        "Q10_duplicate_rows_removed": len(raw) - raw.order_id.nunique(),
        "Q11_raw_utc_timestamp_rows":
            int(raw.created_at.str.endswith("Z").sum()),
        "Q12_per_assigned_user": means.to_dict(),
        "Q12_lift_pct": 100 * (means["free_delivery"] / means["control"] - 1),
        "store_nights": n_stores * n_nights,
        "calendar_store_cost": store_total,
    }


def main():
    p = pandas_answers()
    bq = json.loads((ROOT / "reports/business_answers.json").read_text())
    ue = json.loads((ROOT / "reports/unit_economics_counts.json").read_text())
    checks = []

    def check(name, sql_value, pandas_value):
        ok = abs(float(sql_value) - float(pandas_value)) <= TOL
        checks.append((name, sql_value, pandas_value, ok))

    check("Q1", bq["Q1"][0]["delivered_orders_all_16_weeks"], p["Q1"])
    for row in bq["Q2"]:
        check(f"Q2 {row['city']}", row["net_gmv"],
              p["Q2_net_gmv_by_city"][row["city"]])
    check("Q3", bq["Q3"][0]["night_share_pct"], p["Q3_night_share_pct"])
    for row in bq["Q4"]:
        check(f"Q4 {row['band']}", row["aov_gmv"], p["Q4_aov"][row["band"]])
    for row in bq["Q5"]:
        check(f"Q5 {row['band']}", row["on_time_pct"],
              p["Q5_on_time_pct"][row["band"]])
    for row in bq["Q6"]:
        check(f"Q6 {row['band']}", row["contribution_per_order"],
              p["Q6_contribution_per_order"][row["band"]])
    assert bq["Q7"][0]["city"] == p["Q7_worst_city"], "Q7 worst city mismatch"
    for row in bq["Q7"]:
        check(f"Q7 {row['city']}", row["night_contribution_per_order"],
              p["Q7_city_margin"][row["city"]])
    check("Q8", bq["Q8"][0]["night_repeat_rate_pct"], p["Q8_repeat_rate_pct"])
    for row in bq["Q9"]:
        check(f"Q9 {row['band']}", row["refund_rate_pct"],
              p["Q9_refund_rate_pct"][row["band"]])
    check("Q10", bq["Q10"][0]["duplicate_rows_removed"],
          p["Q10_duplicate_rows_removed"])
    check("Q11", bq["Q11"][0]["raw_utc_timestamp_rows"],
          p["Q11_raw_utc_timestamp_rows"])
    for row in bq["Q12"]:
        check(f"Q12 {row['experiment_group']}",
              row["night_orders_per_assigned_user"],
              p["Q12_per_assigned_user"][row["experiment_group"]])
    lift = [r for r in bq["Q12"]
            if r["experiment_group"] == "free_delivery"][0]["lift_vs_control_pct"]
    check("Q12 lift", lift, p["Q12_lift_pct"])
    rec = ue["reconciliation"][0]
    check("store_nights", rec["store_nights"], p["store_nights"])
    check("calendar_store_cost", rec["calendar_store_cost"],
          p["calendar_store_cost"])

    failed = [c for c in checks if not c[3]]
    for name, sql_v, pd_v, ok in checks:
        print(f"{'PASS' if ok else 'FAIL'}  {name}: SQL={float(sql_v):,.4f} "
              f"Pandas={float(pd_v):,.4f}")
    print(f"\n{len(checks) - len(failed)}/{len(checks)} checks passed")
    if failed:
        raise SystemExit(1)
    return checks


if __name__ == "__main__":
    main()
