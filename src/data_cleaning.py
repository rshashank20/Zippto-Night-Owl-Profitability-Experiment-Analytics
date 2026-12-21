"""Module 1 - Zippto Night Owl: data quality, cleaning and validation.

Reads the raw competition files from ``data/raw/`` (never modifies them),
applies the cleaning rules below and writes:

- ``data/processed/clean_orders.parquet`` - one row per order/refund
- ``reports/data_quality_counts.json``     - machine-readable audit trail

Cleaning rules, in order (each step is counted in the audit trail):

1. Timestamps -> IST. ``legacy_pos`` rows carry UTC timestamps (suffix
   ``Z``); ``app`` rows are already IST wall-clock. Conversion happens
   BEFORE any night/day classification, because 19:00 UTC is 00:30 IST
   the next day - a night order.
2. City spellings -> 4 canonical cities (Bombay -> Mumbai,
   BLR/Bangalore -> Bengaluru, Gurgaon -> Gurugram, Hyd -> Hyderabad,
   plus case/whitespace variants).
3. Duplicates: the same ``order_id`` can appear in both source systems.
   We first validate that duplicate groups agree on every economic and
   identity field (customer, store, rider, status, GMV, discount, fee,
   promo, minutes, test flag) AND on the normalised fields
   (``created_at_ist`` and canonical ``city_clean``), differing only in
   raw city spelling and/or raw timestamp format, then keep one row per
   ``order_id``, preferring the ``app`` row (native IST).
4. Test orders (``is_test``) removed. They all belong to a QA customer
   that does not exist in ``customers.csv``.
5. Refunds stay as separate negative-GMV rows (status ``REFUNDED``).
   Their ``order_id`` is the original order id plus ``-R``; we expose
   that link as ``original_order_id``. Refunds are not orders, so they
   never enter order counts, but net GMV / refund rate need them.
   Most refunds are partial; a small number refund the full GMV.
   IMPORTANT for later modules: a refund row's own timestamp often
   falls in a different night/day band (or even on the other side of
   the launch boundary) than its original order, so financial
   analysis must attribute each refund to its original delivered
   order, never classify it by the refund row's timestamp.
6. Cancelled orders stay in the file with their status; downstream
   analysis filters to delivered orders.

Derived fields: ``hour_ist``, ``date_ist``, ``week_start`` (Monday),
``is_night`` (00:00 <= IST < 04:00), ``since_launch``
(>= 2026-09-28 00:00 IST), ``original_order_id``.

Run from the repo root:  ``python src/data_cleaning.py``
"""

import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
PROCESSED_DIR = ROOT / "data" / "processed"
REPORTS_DIR = ROOT / "reports"

LAUNCH_DATE = pd.Timestamp("2026-09-28 00:00:00")  # IST, per brief
CANONICAL_CITIES = ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]
CITY_MAP = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "blr": "Bengaluru",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "gurugram": "Gurugram",
    "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad",
    "hyd": "Hyderabad",
}
# Fields that must agree inside a duplicate order_id group before we
# are allowed to drop the extra copies. Includes the normalised
# timestamp and canonical city: raw copies may spell the city
# differently and stamp the time in UTC vs IST, but after
# normalisation they must describe the same instant in the same city.
DUPLICATE_AGREEMENT_FIELDS = [
    "customer_id", "store_id", "rider_id", "status", "gmv", "discount",
    "delivery_fee", "promo_code", "promised_minutes", "delivered_minutes",
    "is_test", "created_at_ist", "city_clean",
]
NUMERIC_COLUMNS = [
    "gmv", "discount", "delivery_fee", "promised_minutes", "delivered_minutes",
]


def load_raw(raw_dir=RAW_DIR):
    """Load every supplied file as-is (strings for orders, so nothing is
    silently coerced before we have audited it)."""
    tables = {
        "orders": pd.read_csv(raw_dir / "orders.csv", dtype=str, keep_default_na=False),
        "customers": pd.read_csv(raw_dir / "customers.csv", dtype=str, keep_default_na=False),
        "stores": pd.read_csv(raw_dir / "stores.csv", dtype=str, keep_default_na=False),
        "riders": pd.read_csv(raw_dir / "riders.csv", dtype=str, keep_default_na=False),
        "experiment_assignment": pd.read_csv(
            raw_dir / "experiment_assignment.csv", dtype=str, keep_default_na=False
        ),
        "cost_rider_by_hour": pd.read_csv(raw_dir / "cost_rider_by_hour.csv"),
    }
    tables["cost_sheet"] = json.loads((raw_dir / "cost_sheet.json").read_text())
    return tables


def audit_raw(orders):
    """Counts describing the raw orders file, before any cleaning."""
    return {
        "raw_rows": int(len(orders)),
        "raw_status_counts": orders["status"].value_counts().to_dict(),
        "raw_city_spellings": orders["city"].value_counts().to_dict(),
        "source_system_counts": orders["source_system"].value_counts().to_dict(),
        "utc_timestamp_rows": int(orders["created_at"].str.endswith("Z").sum()),
        "test_rows": int((orders["is_test"] == "True").sum()),
        "duplicate_order_id_extra_rows": int(orders.duplicated("order_id").sum()),
        "exact_duplicate_rows": int(orders.duplicated().sum()),
        "empty_cells_by_column": {
            c: int((orders[c] == "").sum()) for c in orders.columns
        },
    }


def convert_timestamps_to_ist(orders):
    """Add ``created_at_ist`` (naive IST wall-clock).

    UTC rows are identified by the ``Z`` suffix, which in this dataset
    is exactly the ``legacy_pos`` source system; ``app`` rows are
    already IST. Returns (orders, audit_dict).
    """
    is_utc = orders["created_at"].str.endswith("Z")
    created_ist = pd.Series(pd.NaT, index=orders.index, dtype="datetime64[ns]")
    created_ist.loc[is_utc] = (
        pd.to_datetime(orders.loc[is_utc, "created_at"], utc=True)
        .dt.tz_convert("Asia/Kolkata")
        .dt.tz_localize(None)
    )
    created_ist.loc[~is_utc] = pd.to_datetime(orders.loc[~is_utc, "created_at"])
    orders = orders.copy()
    orders["created_at_ist"] = created_ist
    audit = {
        "utc_rows_converted": int(is_utc.sum()),
        "ist_rows_kept_as_is": int((~is_utc).sum()),
        "utc_rows_by_source": orders.loc[is_utc, "source_system"]
        .value_counts()
        .to_dict(),
        "ist_range": [str(created_ist.min()), str(created_ist.max())],
        "unparseable_timestamps": int(created_ist.isna().sum()),
    }
    return orders, audit


def standardise_cities(orders):
    """Map every city spelling to one of the 4 canonical cities."""
    orders = orders.copy()
    orders["city_clean"] = orders["city"].str.strip().str.lower().map(CITY_MAP)
    audit = {
        "rows_with_noncanonical_spelling": int(
            (orders["city"] != orders["city_clean"]).sum()
        ),
        "unmapped_city_rows": int(orders["city_clean"].isna().sum()),
        "canonical_city_counts_raw_stage": orders["city_clean"]
        .value_counts()
        .to_dict(),
    }
    return orders, audit


def validate_duplicates(orders):
    """Check duplicate order_id groups before dropping anything.

    Returns an audit dict; raises if a duplicate group disagrees on an
    economic/identity field or on the normalised IST timestamp /
    canonical city (that would mean two different orders share an id,
    or the UTC->IST / city normalisation is wrong, and blind
    deduplication would destroy data). Requires ``created_at_ist`` and
    ``city_clean`` to exist, i.e. runs after timestamp conversion and
    city standardisation.
    """
    group_sizes = orders.groupby("order_id").size()
    duplicate_ids = group_sizes[group_sizes > 1].index
    dup_rows = orders[orders["order_id"].isin(duplicate_ids)]
    differing = {
        field: int((dup_rows.groupby("order_id")[field].nunique() > 1).sum())
        for field in DUPLICATE_AGREEMENT_FIELDS + ["city", "source_system", "created_at"]
    }
    bad = {f: n for f, n in differing.items() if f in DUPLICATE_AGREEMENT_FIELDS and n}
    if bad:
        raise ValueError(f"Duplicate order_id groups disagree on: {bad}")
    # Explicit headline checks (also in groups_differing_by_field):
    # after normalisation, copies of the same order must be the same
    # instant in the same canonical city.
    assert differing["created_at_ist"] == 0, "duplicate groups disagree on IST timestamp"
    assert differing["city_clean"] == 0, "duplicate groups disagree on canonical city"
    return {
        "duplicate_groups": int(len(duplicate_ids)),
        "duplicate_extra_rows": int(len(orders) - orders["order_id"].nunique()),
        "groups_differing_by_field": differing,
        "groups_differing_on_normalised_ist_timestamp": differing["created_at_ist"],
        "groups_differing_on_canonical_city": differing["city_clean"],
    }


def deduplicate(orders):
    """Keep one row per order_id, preferring the app row (native IST)."""
    ranked = orders.assign(_prefer=(orders["source_system"] != "app").astype(int))
    deduped = (
        ranked.sort_values("_prefer", kind="stable")
        .drop_duplicates("order_id", keep="first")
        .drop(columns="_prefer")
        .sort_index()
    )
    audit = {
        "rows_before_dedupe": int(len(orders)),
        "rows_after_dedupe": int(len(deduped)),
        "rows_removed": int(len(orders) - len(deduped)),
        "status_after_dedupe": deduped["status"].value_counts().to_dict(),
    }
    return deduped, audit


def remove_test_orders(orders):
    test_mask = orders["is_test"] == "True"
    audit = {
        "test_rows_removed": int(test_mask.sum()),
        "test_status_counts": orders.loc[test_mask, "status"].value_counts().to_dict(),
        "test_customer_ids": sorted(orders.loc[test_mask, "customer_id"].unique()),
        "rows_after_test_removal": int((~test_mask).sum()),
    }
    return orders.loc[~test_mask].copy(), audit


def link_refunds(orders):
    """Expose original_order_id: refund id 'O123-R' -> 'O123'.

    Validates that every refund links to a delivered original, belongs
    to the same customer/store (asserted), and is at most the original
    GMV. Most refunds are partial; a small number are full-GMV.
    Also counts refunds whose own timestamp falls in a different
    night/day band, or on the other side of the launch boundary, than
    the original order - later financial analysis must attribute
    refunds to the original delivered order, not the refund row.
    Requires ``created_at_ist`` (runs after timestamp conversion).
    """
    orders = orders.copy()
    is_refund = orders["status"] == "REFUNDED"
    orders["original_order_id"] = orders["order_id"].where(
        ~is_refund, orders["order_id"].str.removesuffix("-R")
    )
    refunds = orders[is_refund]
    delivered = orders[orders["status"] == "DELIVERED"].set_index("order_id")
    linked = refunds["original_order_id"].isin(delivered.index)
    originals = delivered.reindex(refunds["original_order_id"])

    same_customer = refunds["customer_id"].values == originals["customer_id"].values
    same_store = refunds["store_id"].values == originals["store_id"].values
    assert linked.all(), "refund without a delivered original order"
    assert same_customer.all(), "refund customer differs from original order"
    assert same_store.all(), "refund store differs from original order"

    refund_abs_gmv = refunds["gmv"].abs().values
    original_gmv = originals["gmv"].values
    full_gmv = refund_abs_gmv >= original_gmv - 1e-9
    refund_is_night = refunds["created_at_ist"].dt.hour.values < 4
    original_is_night = originals["created_at_ist"].dt.hour.values < 4
    refund_since_launch = refunds["created_at_ist"].values >= LAUNCH_DATE.to_datetime64()
    original_since_launch = (
        originals["created_at_ist"].values >= LAUNCH_DATE.to_datetime64()
    )
    audit = {
        "refund_rows": int(is_refund.sum()),
        "refunds_with_R_suffix": int(refunds["order_id"].str.endswith("-R").sum()),
        "refunds_linked_to_delivered_original": int(linked.sum()),
        "refunds_same_customer_as_original": int(same_customer.sum()),
        "refunds_same_store_as_original": int(same_store.sum()),
        "refunds_exceeding_original_gmv": int(
            (refund_abs_gmv > original_gmv + 1e-9).sum()
        ),
        "full_gmv_refunds": int(full_gmv.sum()),
        "partial_refunds": int((~full_gmv).sum()),
        "refunds_crossing_night_day_vs_original": int(
            (refund_is_night != original_is_night).sum()
        ),
        "refunds_crossing_launch_boundary_vs_original": int(
            (refund_since_launch != original_since_launch).sum()
        ),
        "refund_gmv_total": float(refunds["gmv"].sum()),
    }
    return orders, audit


def validate_referential_integrity(orders, tables):
    """Foreign keys from orders to each dimension; joins must not
    multiply rows (dimension primary keys are unique)."""
    checks = {}
    for table, key in [
        ("customers", "customer_id"),
        ("stores", "store_id"),
        ("riders", "rider_id"),
    ]:
        dim = tables[table]
        checks[table] = {
            "dimension_rows": int(len(dim)),
            "dimension_unique_keys": int(dim[key].nunique()),
            "orphan_order_rows": int((~orders[key].isin(dim[key])).sum()),
        }
    experiment = tables["experiment_assignment"]
    customers = tables["customers"]
    # Assignment key must be unique and cover customers exactly 1:1,
    # otherwise joining it to orders/customers would multiply rows or
    # silently drop users from the experiment denominator.
    assert experiment["customer_id"].is_unique, (
        "experiment_assignment customer_id is not unique"
    )
    assert set(experiment["customer_id"]) == set(customers["customer_id"]), (
        "experiment_assignment is not an exact 1:1 match with customers"
    )
    checks["experiment_assignment"] = {
        "rows": int(len(experiment)),
        "unique_customers": int(experiment["customer_id"].nunique()),
        "group_counts": experiment["experiment_group"].value_counts().to_dict(),
        "assigned_not_in_customers": int(
            (~experiment["customer_id"].isin(customers["customer_id"])).sum()
        ),
        "customers_not_assigned": int(
            (~customers["customer_id"].isin(experiment["customer_id"])).sum()
        ),
    }
    return checks


def add_derived_fields(orders):
    orders = orders.copy()
    orders["hour_ist"] = orders["created_at_ist"].dt.hour
    orders["date_ist"] = orders["created_at_ist"].dt.date
    orders["week_start"] = (
        orders["created_at_ist"] - pd.to_timedelta(orders["created_at_ist"].dt.day_of_week, unit="D")
    ).dt.normalize()
    orders["is_night"] = orders["hour_ist"] < 4  # 00:00 inclusive, 04:00 exclusive
    orders["since_launch"] = orders["created_at_ist"] >= LAUNCH_DATE
    return orders


def clean_orders(tables):
    """Full pipeline. Returns (clean_orders_df, audit_dict)."""
    orders = tables["orders"].copy()
    audit = {"raw": audit_raw(orders)}

    orders, audit["timestamps"] = convert_timestamps_to_ist(orders)
    orders, audit["cities"] = standardise_cities(orders)
    for column in NUMERIC_COLUMNS:
        orders[column] = pd.to_numeric(orders[column], errors="coerce")
    audit["duplicates"] = validate_duplicates(orders)
    orders, audit["dedupe"] = deduplicate(orders)
    orders, audit["test_orders"] = remove_test_orders(orders)
    orders["is_test"] = orders["is_test"] == "True"  # all False after removal
    orders, audit["refunds"] = link_refunds(orders)
    audit["referential_integrity"] = validate_referential_integrity(orders, tables)
    orders = add_derived_fields(orders)

    audit["final"] = {
        "rows": int(len(orders)),
        "status_counts": orders["status"].value_counts().to_dict(),
        "delivered_orders": int((orders["status"] == "DELIVERED").sum()),
        "unique_order_ids": int(orders["order_id"].nunique()),
        "city_counts": orders["city_clean"].value_counts().to_dict(),
        "delivered_gmv_total": float(
            orders.loc[orders["status"] == "DELIVERED", "gmv"].sum()
        ),
        "refund_gmv_total": float(
            orders.loc[orders["status"] == "REFUNDED", "gmv"].sum()
        ),
    }
    # Row reconciliation: raw - duplicates - test = final.
    audit["final"]["row_reconciliation"] = {
        "raw_rows": audit["raw"]["raw_rows"],
        "minus_duplicate_rows": audit["dedupe"]["rows_removed"],
        "minus_test_rows": audit["test_orders"]["test_rows_removed"],
        "equals_final_rows": audit["final"]["rows"],
        "balances": (
            audit["raw"]["raw_rows"]
            - audit["dedupe"]["rows_removed"]
            - audit["test_orders"]["test_rows_removed"]
            == audit["final"]["rows"]
        ),
    }
    return orders, audit


def main():
    tables = load_raw()
    clean, audit = clean_orders(tables)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    clean.to_parquet(PROCESSED_DIR / "clean_orders.parquet", index=False)
    (REPORTS_DIR / "data_quality_counts.json").write_text(
        json.dumps(audit, indent=2, default=str)
    )
    print(json.dumps(audit, indent=2, default=str))
    print(f"\nWrote {len(clean):,} rows to data/processed/clean_orders.parquet")


if __name__ == "__main__":
    main()
