# Zippto Night Owl - Profitability & Experiment Analytics

India AI Open Round 2 (Data Analyst, Gen AI - Build): are late-night
(00:00-04:00 IST) grocery orders making or losing money, and did free
night delivery change behaviour?

## Status

- **Module 1 (done): data quality, cleaning and validation** -
  340,249 raw rows -> 335,647 cleaned rows (316,981 delivered,
  10,005 refund rows, 8,661 cancelled). See
  `reports/data_quality_audit.md`.
- Later modules: unit economics, the 12 business questions, experiment
  readout, dashboard, CFO memo.

## Layout

```
notebooks/01_data_audit.ipynb      exploration of every supplied file
notebooks/02_data_cleaning.ipynb   pipeline run + audit trail
src/data_cleaning.py               cleaning pipeline (single source of truth)
tests/test_data_cleaning.py        validation tests (pytest)
reports/data_quality_audit.md      audit table, schemas, limitations
reports/data_quality_counts.json   machine-readable audit counts
data/raw/                          competition dataset (not committed)
data/processed/clean_orders.parquet  cleaned output (not committed, ~15 MB)
```

## Reproduce

1. Put the competition dataset files in `data/raw/`
   (orders/customers/stores/riders/experiment_assignment CSVs,
   cost_rider_by_hour.csv, cost_sheet.json).
2. `pip install -r requirements.txt`
3. `python src/data_cleaning.py` - writes the parquet + audit counts.
4. `python -m pytest tests/ -q` - validation checks.

Raw data and the processed parquet are gitignored: the dataset belongs
to the competition and the parquet is a large binary that the pipeline
regenerates deterministically.

## Dashboard data loading (planned)

The future Streamlit dashboard will not read `data/raw/` or the
processed parquet from the repo (both gitignored). Instead, the
dashboard module will generate small aggregated extracts (daily/hourly
city-level metric tables as CSV) from the cleaned data with a script
in `src/`, commit those extracts, and the app will load them. Anyone
reproducing the full pipeline uses the competition dataset link plus
`python src/data_cleaning.py`, then regenerates the extracts.

## Definitions

Night = 00:00 <= IST < 04:00. Since launch = on/after
28 September 2026, 00:00 IST. Answers use cleaned, delivered orders;
refunds are separate negative rows linked via `original_order_id` and
are always attributed to their original delivered order (4,303 refunds
fall in a different night/day band than the original; see
`reports/data_quality_audit.md`).
