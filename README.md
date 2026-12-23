# Zippto Night Owl - Profitability & Experiment Analytics

India AI Open Round 2 (Data Analyst, Gen AI - Build): are late-night
(00:00-04:00 IST) grocery orders making or losing money, and did free
night delivery change behaviour?

## Status

- **Module 1 (done): data quality, cleaning and validation** -
  340,249 raw rows -> 335,647 cleaned rows (316,981 delivered,
  10,005 refund rows, 8,661 cancelled). See
  `reports/data_quality_audit.md`.
- **Module 2/3 (done): unit economics + 12 business questions** -
  night contribution -Rs 21.52/order vs day +Rs 97.17/order since launch;
  worst city Hyderabad (-Rs 52.14/night order). See
  `reports/unit_economics.md` and `reports/business_answers.md`.
- **Dashboard (live):** `dashboard/app.py` (Streamlit + Plotly, native
  light/dark themes) with Executive Overview, Unit Economics, City
  Analysis and Demand & Customer Behaviour tabs over the committed
  order-level extract parts in `dashboard/data/`.
  https://zippto-night-owl-profitability-experiment.streamlit.app/
- **Module 4 (done): experiment analysis** - free night delivery lifts
  night orders/assigned customer but variable contribution per assigned
  customer falls; the demand effect declines over 8 weeks and is indistinguishable from zero by week 8, while combined day+night variable contribution also falls. See
  `reports/experiment_analysis.md`.
- Later modules: CFO memo.

## Layout

```
notebooks/01_data_audit.ipynb      exploration of every supplied file
notebooks/02_data_cleaning.ipynb   pipeline run + audit trail
notebooks/03_unit_economics.ipynb  margins + 12 answers + validation
notebooks/04_experiment_analysis.ipynb  experiment readout (ITT, customer-level)
sql/01_analytical_views.sql        DuckDB views (one row per delivered order)
sql/02_unit_economics.sql          margin, city, hourly, break-even queries
sql/03_business_questions.sql      the 12 questions as executable SQL
sql/04_experiment_analysis.sql     customer-level experiment views (ITT)
src/data_cleaning.py               cleaning pipeline (single source of truth)
src/build_analytics.py             runs SQL, writes reports + dashboard extract
src/validate_answers.py            independent Pandas validation of SQL answers
src/experiment_analysis.py         Module 4 statistics + figures + report
src/validate_experiment.py         independent Pandas validation of Module 4
tests/                             validation tests (pytest)
reports/unit_economics.md          margin analysis, waterfall, recommendation
reports/business_answers.md        12 answers with exact SQL
reports/data_quality_audit.md      audit table, schemas, limitations
reports/experiment_analysis.md     Module 4 readout, scorecard, recommendation
reports/figures/                   Module 4 charts (CI, novelty, economics)
dashboard/app.py                   Streamlit dashboard (extract in dashboard/data/)
data/raw/                          competition dataset (not committed)
data/processed/clean_orders.parquet  cleaned output (not committed, ~15 MB)
```

## Reproduce

1. Put the competition dataset files in `data/raw/`
   (orders/customers/stores/riders/experiment_assignment CSVs,
   cost_rider_by_hour.csv, cost_sheet.json).
2. `pip install -r requirements.txt`
3. `python src/data_cleaning.py` - writes the parquet + audit counts.
4. `python src/build_analytics.py` - unit economics, 12 answers, extract.
5. `python src/validate_answers.py` - Pandas-vs-SQL validation (26 checks).
   `python src/experiment_analysis.py` - Module 4 results/figures/report;
   `python src/validate_experiment.py` - independent Module 4 validation.
6. `python -m pytest tests/ -q` - validation checks.
7. `streamlit run dashboard/app.py` - dashboard locally.

## Deploy dashboard (Streamlit Community Cloud)

1. Push this repo to GitHub (dashboard extract is committed; raw data and
   parquet stay gitignored).
2. share.streamlit.io -> New app -> this repo/branch ->
   main file path `dashboard/app.py`.
3. Deploy; the app reads only the `dashboard/data/orders_since_launch_part*.csv` extract parts
   and `requirements.txt`. No secrets needed.

Raw data and the processed parquet are gitignored: the dataset belongs
to the competition and the parquet is a large binary that the pipeline
regenerates deterministically.

## Dashboard data loading

The dashboard does not read `data/raw/` or the processed parquet (both
gitignored). `src/build_analytics.py` generates an order-level extract
(full `orders_since_launch.csv.gz` locally, plus compact coded
`orders_since_launch_part1-6.csv` parts that the deployed dashboard
reads; since-launch delivered orders with customer_id retained so
distinct-customer metrics recalculate per filter), committed for
deployment. Categorical codes and derived fields are documented in
`src/build_analytics.py` and `dashboard/app.py`. Anyone
reproducing the full pipeline uses the competition dataset plus
`python src/data_cleaning.py` and `python src/build_analytics.py` to
regenerate it.

## Definitions

Night = 00:00 <= IST < 04:00. Since launch = on/after
28 September 2026, 00:00 IST. Answers use cleaned, delivered orders;
refunds are separate negative rows linked via `original_order_id` and
are always attributed to their original delivered order (4,303 refunds
fall in a different night/day band than the original; see
`reports/data_quality_audit.md`).
