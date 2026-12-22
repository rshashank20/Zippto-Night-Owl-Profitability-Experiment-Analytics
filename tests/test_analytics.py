"""Module 2/3 validation: analytical model, margins, 12 answers.

Run from repo root:  python -m pytest tests/ -q
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from build_analytics import connect, parse_queries  # noqa: E402
from validate_answers import pandas_answers  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def con():
    return connect()


def one(con, sql):
    return con.execute(sql).fetchone()[0]


def test_one_row_per_delivered_order(con):
    assert one(con, "SELECT COUNT(*) FROM order_contribution") == \
        one(con, "SELECT COUNT(*) FROM delivered_orders") == 316981
    assert one(con, "SELECT COUNT(DISTINCT order_id) "
                    "FROM order_contribution") == 316981


def test_refund_join_no_multiplication_and_attribution(con):
    # Every refund attributed exactly once, to its original order.
    assert one(con, "SELECT SUM(refund_rows) FROM order_contribution") == 10005
    total = one(con, "SELECT SUM(refund_gmv) FROM order_contribution")
    assert total == pytest.approx(-3374553.45, abs=0.01)


def test_store_night_calendar_and_reconciliation(con):
    assert one(con, "SELECT COUNT(*) FROM store_nights") == 896  # 56 x 16
    assert one(con, "SELECT COUNT(DISTINCT night_date) "
                    "FROM store_nights") == 56
    assert float(one(con, "SELECT SUM(store_night_cost) FROM store_nights")) == \
        pytest.approx(2060800.0)
    allocated = one(con, "SELECT SUM(allocated_cost) FROM store_nights")
    unallocated = one(con, "SELECT SUM(unallocated_cost) FROM store_nights")
    assert float(allocated + unallocated) == pytest.approx(2060800.0)
    on_orders = one(con, "SELECT SUM(allocated_store_cost) "
                         "FROM order_contribution "
                         "WHERE since_launch AND is_night")
    assert float(on_orders) == pytest.approx(float(allocated), abs=0.01)


def test_night_day_partition_complete(con):
    total = one(con, "SELECT COUNT(*) FROM order_contribution "
                     "WHERE since_launch")
    night = one(con, "SELECT COUNT(*) FROM order_contribution "
                     "WHERE since_launch AND is_night")
    day = one(con, "SELECT COUNT(*) FROM order_contribution "
                   "WHERE since_launch AND NOT is_night")
    assert night + day == total == 173726


def test_margin_reconciliation_components(con):
    # contribution = net_revenue - rider - packaging - allocated store
    bad = one(con, """
        SELECT COUNT(*) FROM order_contribution
        WHERE ABS(contribution - (net_revenue - rider_cost - packaging_cost
              - allocated_store_cost)) > 0.001""")
    assert bad == 0


def test_sql_matches_pandas():
    # validate_answers.main asserts all 26 comparisons; reuse its logic.
    from validate_answers import main
    checks = main()
    assert all(ok for *_, ok in checks)


def test_headline_answers(con):
    p = pandas_answers()
    assert p["Q1"] == 316981
    assert p["Q6_contribution_per_order"]["night"] == pytest.approx(-21.52, abs=0.01)
    assert p["Q6_contribution_per_order"]["day"] == pytest.approx(97.17, abs=0.01)
    assert p["Q7_worst_city"] == "Hyderabad"
    assert p["Q12_lift_pct"] == pytest.approx(14.85, abs=0.01)


def test_all_twelve_queries_present():
    queries = parse_queries(ROOT / "sql/03_business_questions.sql")
    assert sorted(queries, key=lambda q: int(q[1:])) == \
        [f"Q{i}" for i in range(1, 13)]


def test_q10_q11_computed_from_raw_not_hardcoded(con):
    queries = parse_queries(ROOT / "sql/03_business_questions.sql")
    for qid, literal in (("Q10", "3702"), ("Q11", "102224")):
        sql = queries[qid]
        assert "data/raw/orders.csv" in sql
        assert literal not in sql.replace(",", "")
    # Executed SQL values match independent raw recomputation.
    p = pandas_answers()
    q10 = con.execute(queries["Q10"]).fetchone()[0]
    q11 = con.execute(queries["Q11"]).fetchone()[0]
    assert q10 == p["Q10_duplicate_rows_removed"] == 3702
    assert q11 == p["Q11_raw_utc_timestamp_rows"] == 102224


def test_dashboard_repeat_rate_filter_context():
    import pandas as pd
    sys.path.insert(0, str(ROOT / "dashboard"))
    from metrics import night_repeat_rate, repeat_rate
    df = pd.read_csv(ROOT / "dashboard/data/orders_since_launch.csv.gz")
    # Repeat follows the active filter: day-only vs night-only differ.
    assert repeat_rate(df[df.band == "day"]) == pytest.approx(80.20, abs=0.01)
    assert repeat_rate(df[df.band == "night"]) == pytest.approx(85.72, abs=0.01)
    # Q8 night metric ignores day orders even in a mixed frame.
    assert night_repeat_rate(df) == pytest.approx(85.72, abs=0.01)
    assert repeat_rate(df) != pytest.approx(night_repeat_rate(df), abs=0.01)
    # Synthetic: a customer repeating only across bands counts in the
    # combined filter but in neither single-band filter.
    toy = pd.DataFrame({"customer_id": ["a", "a", "b"],
                        "band": ["day", "night", "day"]})
    assert repeat_rate(toy) == pytest.approx(50.0)
    assert repeat_rate(toy[toy.band == "day"]) == pytest.approx(0.0)
    assert night_repeat_rate(toy) == pytest.approx(0.0)


def test_dashboard_extract_parts_and_metrics():
    """Committed split extract reproduces headline dashboard numbers."""
    import glob

    import pandas as pd
    sys.path.insert(0, str(ROOT / "dashboard"))
    from metrics import (break_even, indian_group, inr_compact,
                         night_repeat_rate, refund_rate)
    parts = sorted(glob.glob(
        str(ROOT / "dashboard/data/orders_since_launch_part*.csv")))
    assert len(parts) == 6
    for part in parts:  # each part small enough to push individually
        assert Path(part).stat().st_size < 1_800_000
    df = pd.concat([pd.read_csv(p) for p in parts], ignore_index=True)
    assert len(df) == 173726
    df["band"] = df["band"].map({1: "night", 0: "day"})
    df["contribution"] = (df.net_revenue - df.rider_cost - 7
                          - df.allocated_store_cost)
    night, day = df[df.band == "night"], df[df.band == "day"]
    assert night.contribution.mean() == pytest.approx(-21.52, abs=0.01)
    assert day.contribution.mean() == pytest.approx(97.17, abs=0.01)
    assert night_repeat_rate(df) == pytest.approx(85.72, abs=0.01)
    assert refund_rate(night) == pytest.approx(2.72, abs=0.01)
    assert refund_rate(day) == pytest.approx(1.81, abs=0.01)
    be = break_even(night, 56, 16)
    assert be["actual"] == pytest.approx(32.7, abs=0.1)
    assert be["break_even"] == pytest.approx(47.2, abs=0.2)
    assert inr_compact(97_003_805) == "₹9.70 Cr"
    assert inr_compact(-631_513) == "-₹6.32 L"
    assert indian_group(173726) == "1,73,726"
