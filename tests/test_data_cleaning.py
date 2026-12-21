"""Validation tests for Module 1 cleaning.

Run from repo root:  python -m pytest tests/ -q
The pipeline is executed once (module-scoped fixture) on the real raw
data in data/raw/; assertions check the competition definitions and
reconciliations, not hardcoded answer values beyond row accounting
that must balance by construction.
"""

import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from data_cleaning import (  # noqa: E402
    CANONICAL_CITIES,
    LAUNCH_DATE,
    clean_orders,
    load_raw,
)


@pytest.fixture(scope="module")
def cleaned():
    tables = load_raw()
    clean, audit = clean_orders(tables)
    return tables, clean, audit


def test_unique_order_ids(cleaned):
    _, clean, _ = cleaned
    assert clean["order_id"].is_unique


def test_valid_cities_only(cleaned):
    _, clean, audit = cleaned
    assert set(clean["city_clean"].unique()) == set(CANONICAL_CITIES)
    assert audit["cities"]["unmapped_city_rows"] == 0


def test_timestamps_all_ist_and_parseable(cleaned):
    _, clean, audit = cleaned
    assert clean["created_at_ist"].notna().all()
    assert audit["timestamps"]["unparseable_timestamps"] == 0
    # Every UTC (Z-suffix) raw row was converted, none left unconverted.
    assert audit["timestamps"]["utc_rows_converted"] == audit["raw"]["utc_timestamp_rows"]


def test_utc_conversion_lands_in_ist(cleaned):
    """A known UTC row: 2026-08-24T13:17:47Z must become 18:47:47 IST."""
    tables, clean, _ = cleaned
    raw = tables["orders"]
    utc_row = raw[raw["created_at"] == "2026-08-24T13:17:47Z"].iloc[0]
    match = clean[clean["order_id"] == utc_row["order_id"]]
    if len(match):  # row may have been a duplicate/test row
        assert match.iloc[0]["created_at_ist"] == pd.Timestamp("2026-08-24 18:47:47")


def test_no_test_orders_remain(cleaned):
    _, clean, _ = cleaned
    assert not clean["is_test"].any()
    assert "C_TEST_QA" not in set(clean["customer_id"])


def test_refund_reconciliation(cleaned):
    _, clean, audit = cleaned
    refunds = clean[clean["status"] == "REFUNDED"]
    delivered_ids = set(clean.loc[clean["status"] == "DELIVERED", "order_id"])
    assert (refunds["gmv"] < 0).all()
    assert refunds["original_order_id"].isin(delivered_ids).all()
    assert audit["refunds"]["refunds_exceeding_original_gmv"] == 0
    assert audit["refunds"]["refunds_linked_to_delivered_original"] == len(refunds)


def test_referential_integrity(cleaned):
    tables, clean, audit = cleaned
    for table, key in [("customers", "customer_id"), ("stores", "store_id"),
                       ("riders", "rider_id")]:
        assert clean[key].isin(tables[table][key]).all(), table
        assert audit["referential_integrity"][table]["orphan_order_rows"] == 0
        # Dimension keys unique -> joins cannot multiply rows.
        assert tables[table][key].is_unique, table


def test_night_window_boundaries(cleaned):
    _, clean, _ = cleaned
    night = clean[clean["is_night"]]
    day = clean[~clean["is_night"]]
    assert night["hour_ist"].between(0, 3).all()       # 00:00 <= t < 04:00
    assert day["hour_ist"].between(4, 23).all()
    assert (clean["is_night"] == (clean["created_at_ist"].dt.hour < 4)).all()


def test_launch_date_boundary(cleaned):
    _, clean, _ = cleaned
    assert (clean["since_launch"] == (clean["created_at_ist"] >= LAUNCH_DATE)).all()
    assert clean.loc[clean["since_launch"], "created_at_ist"].min() >= LAUNCH_DATE
    assert clean.loc[~clean["since_launch"], "created_at_ist"].max() < LAUNCH_DATE


def test_financial_sanity(cleaned):
    _, clean, _ = cleaned
    delivered = clean[clean["status"] == "DELIVERED"]
    assert (delivered["gmv"] > 0).all()
    assert (clean["discount"] >= 0).all()
    assert (clean["delivery_fee"] >= 0).all()
    # No delivered order discounted below zero after test removal.
    assert (delivered["discount"] <= delivered["gmv"] + 1e-9).all()


def test_missing_values_and_types(cleaned):
    _, clean, _ = cleaned
    for column in ["order_id", "customer_id", "store_id", "city_clean",
                   "created_at_ist", "status", "gmv"]:
        assert clean[column].notna().all(), column
    # delivered_minutes is only meaningful for delivered orders.
    assert clean.loc[clean["status"] == "DELIVERED", "delivered_minutes"].notna().all()
    assert clean.loc[clean["status"] != "DELIVERED", "delivered_minutes"].isna().all()
    assert pd.api.types.is_datetime64_any_dtype(clean["created_at_ist"])
    assert pd.api.types.is_numeric_dtype(clean["gmv"])


def test_row_reconciliation(cleaned):
    _, clean, audit = cleaned
    rec = audit["final"]["row_reconciliation"]
    assert rec["balances"]
    assert rec["raw_rows"] - rec["minus_duplicate_rows"] - rec["minus_test_rows"] == len(clean)
    status_total = sum(audit["final"]["status_counts"].values())
    assert status_total == len(clean)


def test_duplicate_groups_were_safe_to_drop(cleaned):
    _, _, audit = cleaned
    differing = audit["duplicates"]["groups_differing_by_field"]
    for field in ["customer_id", "store_id", "status", "gmv", "discount",
                  "delivery_fee"]:
        assert differing[field] == 0, field


def test_duplicate_groups_agree_after_normalisation(cleaned):
    """Copies of one order may differ in raw spelling/format, but after
    normalisation they must be the same IST instant, same city."""
    _, _, audit = cleaned
    differing = audit["duplicates"]["groups_differing_by_field"]
    assert differing["created_at_ist"] == 0
    assert differing["city_clean"] == 0
    assert audit["duplicates"]["groups_differing_on_normalised_ist_timestamp"] == 0
    assert audit["duplicates"]["groups_differing_on_canonical_city"] == 0


def test_experiment_assignment_key_unique_1to1(cleaned):
    tables, _, audit = cleaned
    experiment = tables["experiment_assignment"]
    customers = tables["customers"]
    assert experiment["customer_id"].is_unique
    assert set(experiment["customer_id"]) == set(customers["customer_id"])
    check = audit["referential_integrity"]["experiment_assignment"]
    assert check["rows"] == check["unique_customers"] == len(customers)
    assert check["assigned_not_in_customers"] == 0
    assert check["customers_not_assigned"] == 0


def test_refund_customer_store_consistency(cleaned):
    _, clean, audit = cleaned
    refunds = clean[clean["status"] == "REFUNDED"]
    delivered = clean[clean["status"] == "DELIVERED"].set_index("order_id")
    originals = delivered.reindex(refunds["original_order_id"])
    assert (refunds["customer_id"].values == originals["customer_id"].values).all()
    assert (refunds["store_id"].values == originals["store_id"].values).all()
    assert audit["refunds"]["refunds_same_customer_as_original"] == len(refunds)
    assert audit["refunds"]["refunds_same_store_as_original"] == len(refunds)


def test_refund_full_partial_and_boundary_crossing(cleaned):
    """Full + partial must partition refunds; crossing counts in the
    audit must match an independent recomputation from timestamps."""
    _, clean, audit = cleaned
    refunds = clean[clean["status"] == "REFUNDED"]
    delivered = clean[clean["status"] == "DELIVERED"].set_index("order_id")
    originals = delivered.reindex(refunds["original_order_id"])
    full = refunds["gmv"].abs().values >= originals["gmv"].values - 1e-9
    assert audit["refunds"]["full_gmv_refunds"] == int(full.sum())
    assert audit["refunds"]["partial_refunds"] == int((~full).sum())
    assert audit["refunds"]["full_gmv_refunds"] + audit["refunds"]["partial_refunds"] == len(refunds)
    crossing_night = (
        (refunds["created_at_ist"].dt.hour.values < 4)
        != (originals["created_at_ist"].dt.hour.values < 4)
    )
    crossing_launch = (
        (refunds["created_at_ist"].values >= LAUNCH_DATE.to_datetime64())
        != (originals["created_at_ist"].values >= LAUNCH_DATE.to_datetime64())
    )
    assert audit["refunds"]["refunds_crossing_night_day_vs_original"] == int(crossing_night.sum())
    assert audit["refunds"]["refunds_crossing_launch_boundary_vs_original"] == int(crossing_launch.sum())
