# Module 1 - Data Quality Audit: Zippto Night Owl

India AI Open, Round 2, Data Analyst (Gen AI) - Build.
Pipeline: `src/data_cleaning.py` · Notebooks: `01_data_audit.ipynb`,
`02_data_cleaning.ipynb` · Tests: `tests/test_data_cleaning.py` (17 passed)
· Machine-readable counts: `reports/data_quality_counts.json`

Definitions used throughout (from the brief): **night** = order placed
00:00 <= IST < 04:00; **since launch** = placed on/after
28 September 2026, 00:00 IST; business answers are computed on cleaned,
delivered orders. Costs (for later modules): net revenue = 22% of
(GMV - discount) + delivery fee; packaging Rs 7/order; night store cost
Rs 2,300 per night-enabled store per night; rider cost by hour
(Rs 58 at 00:00-03:59).

## Headline reconciliation

| Stage | Rows | Change |
|---|---:|---:|
| Raw orders | 340,249 | - |
| After deduplication (one row per `order_id`) | 336,547 | -3,702 |
| After test-order removal | 335,647 | -900 |
| Final: DELIVERED | 316,981 | |
| Final: REFUNDED (negative rows, not orders) | 10,005 | |
| Final: CANCELLED | 8,661 | |

340,249 - 3,702 - 900 = 335,647. The reconciliation balances exactly
(asserted in tests). Note the overlap: there are 917 test rows in the
raw file, but 17 of them were duplicate copies already removed at the
dedupe stage, so the sequential test removal is 900. Issue counts
below are measured on the raw file unless stated; removal counts are
sequential, in pipeline order.

## Files, schemas and keys

| File | Rows | Columns | Primary key | Notes |
|---|---:|---|---|---|
| `orders.csv` | 340,249 | order_id, customer_id, store_id, rider_id, city, created_at, source_system, status, gmv, discount, delivery_fee, promo_code, promised_minutes, delivered_minutes, is_test | order_id (after dedupe) | Fact table; refunds are negative-GMV rows with `order_id` = original + `-R` |
| `customers.csv` | 42,000 | customer_id, city, signup_date | customer_id (unique) | |
| `stores.csv` | 28 | store_id, city, night_enabled | store_id (unique) | 7 per city, 4 night-enabled per city (16 total) |
| `riders.csv` | 240 | rider_id, city | rider_id (unique) | |
| `experiment_assignment.csv` | 42,000 | customer_id, experiment_group, assigned_at | customer_id (unique) | free_delivery 21,098 / control 20,902; assigned 2026-09-28 |
| `cost_rider_by_hour.csv` | 24 | hour, rider_cost_per_order | hour | Rs 58 (00-03), Rs 42 (04-05, 22-23), Rs 34 otherwise |
| `cost_sheet.json` | - | gross_margin_on_goods 0.22, packaging Rs 7, night store Rs 2,300/store/night | - | Net revenue formula in notes |

Relationships: `orders.customer_id -> customers`, `orders.store_id ->
stores`, `orders.rider_id -> riders`, refund `original_order_id ->
orders.order_id` (delivered original), `experiment_assignment.customer_id
-> customers` (exact 1:1 coverage: every customer assigned, no extras).

## Audit table

| # | Issue | Detection | Affected rows (raw) | Cleaning method | Before -> after | Business impact if ignored | Validation |
|---|---|---|---:|---|---|---|---|
| 1 | Mixed UTC / IST timestamps | `created_at` suffix `Z`; cross-tab with `source_system` | 102,224 UTC (all `legacy_pos`); 238,025 IST (`app`) | Convert UTC rows to Asia/Kolkata; keep app rows as IST wall-clock; store `created_at_ist` | 2 formats -> 1 IST timestamp, range 2026-08-03 06:00 to 2026-11-23 05:03 IST | Night window is 00:00-04:00 IST; a 19:00 UTC order is 00:30 IST. Classifying before converting mislabels night orders and corrupts every night metric | 0 unparseable; known-row check 13:17:47Z -> 18:47:47 IST in tests |
| 2 | City spelling variants | Distinct `city` values | 13 spellings; 102,359 rows non-canonical | Strip/lowercase then map: Bombay->Mumbai, Bangalore/BLR->Bengaluru, Gurgaon->Gurugram, Hyd->Hyderabad (+ case/space variants) into `city_clean` | 13 spellings -> 4 cities, 0 unmapped | City rankings (Q2, Q7) split one city into 3-4 fake cities | Only 4 canonical values remain (test) |
| 3 | Duplicate orders across source systems | Repeated `order_id` | 3,702 extra rows (1,133 exact duplicates; rest differ only in raw city spelling and/or raw timestamp format) | Validate each duplicate group agrees on customer/store/rider/status/GMV/discount/fee/promo/minutes/test flag AND on normalised `created_at_ist` and canonical `city_clean` (0 groups disagree on any of these), then keep one row per `order_id`, preferring `app` | 340,249 -> 336,547 | Double-counted orders/GMV; inflated repeat rate and experiment frequency; disagreement after normalisation would also signal a wrong UTC->IST or city mapping | `order_id` unique after dedupe (test); agreement check asserts/raises on disagreement, including normalised IST timestamp and canonical city |
| 4 | Test orders | `is_test = True` | 917 raw (886 delivered, 31 cancelled), all customer `C_TEST_QA`, GMV Rs 1 | Remove after dedupe (900 sequential) | 336,547 -> 335,647 | Fake demand, a phantom customer, discount > GMV rows distorting AOV/margin | No test rows / no `C_TEST_QA` remain (test); orphan customer rows drop to 0 |
| 5 | Refunds as negative rows | `status = REFUNDED`, negative GMV | 10,128 raw; 10,005 after dedupe | Keep as separate rows; derive `original_order_id` by stripping `-R`; never count as orders; attribute financially to the original delivered order (see below) | All 10,005 link to a delivered original, same customer and store (asserted), refund <= original GMV: 9,939 partial refunds and 66 full-GMV refunds | Counting refunds as orders understates AOV; dropping them overstates net GMV and hides refund rate (Q9); classifying a refund by its own timestamp misallocates it between night/day and pre/post-launch | Linkage, customer/store consistency, full/partial split and boundary-crossing counts (tests + audit counts) |
| 6 | Cancelled orders mixed with delivered | `status` | 8,793 raw; 8,661 final | Keep with status; downstream filters to delivered | Delivered base = 316,981 | Including cancelled inflates order counts and breaks on-time % | Status counts reconcile to final rows (test) |
| 7 | Missing `delivered_minutes` | Empty cells by status | 18,921 raw = all cancelled + refunded rows | Leave missing; it is not applicable, not lost data | Delivered rows: 0 missing | Imputing would fabricate on-time performance | Delivered non-missing / others missing (test) |
| 8 | Missing `promo_code` | Empty cells | 280,899 raw | Leave empty = no promo applied; discount is 0 on those rows | - | Treating as missing data would drop most orders | Discount >= 0; promo rows carry the discount |
| 9 | Referential integrity | FK membership checks | Raw: 917 order rows reference a customer absent from `customers.csv` (exactly the test rows); stores/riders 0 orphans | Test removal resolves customer orphans; dimension PKs verified unique so joins cannot multiply rows | Orphans 917 -> 0 on all FKs | Inner joins would silently drop rows; duplicate dimension keys would multiply GMV | FK + PK-uniqueness tests |
| 10 | Discount > GMV | Row-level comparison | 163 delivered rows, all test orders (GMV Rs 1, discount up to Rs 75) | Removed with test orders | 0 remain | Negative net revenue artefacts in margin build-up | `discount <= gmv` on delivered (test) |

## Refund attribution rule (binding for later modules)

A refund row's own timestamp is when the refund was recorded, not when
the original order was placed. Measured on the cleaned data
(`reports/data_quality_counts.json`, computed in `link_refunds`):

- **4,303 of 10,005 refunds** fall in a different night/day band than
  their original delivered order.
- **33 refunds** fall on the opposite side of the 28 Sep 2026 launch
  boundary from their original order.
- 66 refunds are full-GMV; the other 9,939 are partial.

Therefore all future financial analysis (net GMV by city, night vs day
margin, refund rate, experiment margin) must attribute each refund to
its **original delivered order** via `original_order_id` - inheriting
the original's city, night/day band and since-launch status - and must
never classify a refund by the refund row's own timestamp. Classifying
by refund timestamp would move thousands of refunds between night and
day and distort exactly the comparison this project exists to make.

## Derived fields

`created_at_ist`, `city_clean`, `original_order_id`, `hour_ist`,
`date_ist`, `week_start` (Monday of the order week), `is_night`
(hour < 4), `since_launch` (>= 2026-09-28 00:00 IST). Boundary rules
are unit-tested: 04:00 is day, 00:00 is night, launch instant is
inclusive.

## Validation summary

17 automated tests pass (`python -m pytest tests/ -q`): unique order
IDs, canonical cities, IST conversion (incl. a known UTC->IST row),
no test orders, refund linkage/reconciliation, refund customer/store
consistency vs original, full/partial refund split and
night-day/launch boundary-crossing counts recomputed independently,
referential integrity, experiment-assignment key uniqueness and exact
1:1 coverage of customers, night-window and launch-date boundaries,
financial sanity (delivered GMV > 0, discount <= GMV, fees >= 0),
missing-value/type checks, row reconciliation, duplicate-safety
including agreement on normalised IST timestamp and canonical city.
The pipeline itself also asserts refund linkage/customer/store
consistency and experiment key uniqueness, so a violation fails the
build, not just the test suite.

## Limitations and assumptions

- `app` timestamps are assumed to already be IST (no offset marker);
  this matches the dataset README ("UTC and IST mixed, `source_system`")
  and duplicate pairs, where the app and legacy copies of the same
  order differ by exactly 5:30.
- Duplicate survival prefers the `app` row; since groups agree on all
  economic fields, the choice affects only city spelling/timestamp
  format, both of which are standardised anyway.
- Refund rows carry no discount/fee/promo and are treated as pure GMV
  reversals; whether delivery fees were refunded is not in the data.
  Refunds are attributed to the original order (see attribution rule
  above); the refund timestamp is retained only as recorded.
- `week_start` uses Monday-start calendar weeks; the brief's "weeks"
  for novelty checks will be defined explicitly in the experiment module.
- Raw files are read-only inputs; `data/raw/` and the processed
  parquet are gitignored (dataset is distributed by the competition;
  parquet is ~15 MB binary). Rebuild with `python src/data_cleaning.py`.
- Future dashboard data loading (planned, not built in this module):
  since raw and processed data are gitignored, the Streamlit app will
  not read them from the repo. The dashboard module will commit small
  aggregated extracts (e.g. daily/hourly city-level metric tables as
  CSV, derived from the cleaned data by a script in `src/`) and the
  app will load those; full reproducibility stays via the dataset
  link in the brief plus `python src/data_cleaning.py`. This keeps
  the repo light, avoids redistributing competition data, and makes
  the deployed app start fast without a 15 MB binary.

## AI assistance log

This module was drafted with AI assistance (code generation and audit
drafting) and executed end-to-end; every count above comes from the
executed pipeline output (`reports/data_quality_counts.json`), not from
the model. Items requiring human verification before submission: the
IST assumption for `app` rows, duplicate-survival choice, and refund
treatment - each is stated above so it can be challenged. One actual
mistake found and fixed during the build: an early draft counted test
removal as 917 after deduplication; the correct sequential count is
900 because 17 test rows were duplicate copies.

Independent review (a second AI system audited the module before
commit; all headline counts and tests were confirmed) produced these
genuine findings, all now fixed and re-verified by execution:

1. Duplicate validation did not explicitly check agreement on the
   normalised IST timestamp and canonical city - only on raw/economic
   fields. Added to the agreement fields, asserted, and counted in
   the audit JSON (0 groups differ on either).
2. Refund timing risk was undocumented: 4,303 refunds cross the
   original order's night/day classification and 33 cross the launch
   boundary. Now computed in code, documented above, with a binding
   attribution rule for later modules.
3. Refunds were described as simply "partial"; in fact 66 cleaned
   refunds are full-GMV and 9,939 are partial. Corrected everywhere.
4. Experiment-assignment key uniqueness and refund customer/store
   consistency were counted but not asserted/tested. Both are now
   pipeline assertions plus dedicated tests.
5. No documented plan for how the future Streamlit dashboard loads
   data given raw/processed are gitignored. Documented above
   (committed aggregated extracts).

After these corrections the pipeline and tests were re-executed:
headline counts are unchanged (340,249 raw, -3,702 duplicates,
-900 test sequential, 335,647 final; 316,981 delivered, 10,005
refunded, 8,661 cancelled) and 17 tests pass.
