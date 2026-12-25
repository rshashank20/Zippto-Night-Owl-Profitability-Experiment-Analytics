# Zippto Night Owl — final report

India AI Open Round 2, Data Analyst (Gen AI) Build. Question: are
late-night (00:00-04:00 IST) grocery orders making or losing money,
and did free night delivery change behaviour enough to pay for itself?

Dashboard: https://zippto-night-owl-profitability-experiment.streamlit.app/
(seven tabs: Executive Overview, Unit Economics, City Analysis,
Demand & Customer Behaviour, Experiment Analysis, Customer Insights &
Forecast, Ask the Data).

## Answer in one page

- **Nights lose money as run; days do not.** Since launch
  (28 Sep-22 Nov 2026): night contribution -Rs 21.52/order
  (29,343 orders, -Rs 6,31,513) vs day +Rs 97.17/order
  (144,383 orders). The gap is mostly the fixed night store cost
  spread over too few orders: each night order contributes
  +Rs 48.71 before store cost, but density is 32.7 orders/store-night
  against 47.2 break-even.
- **Insufficient order density is the largest profitability driver by city, with smaller baskets and higher rider costs also contributing.** Bengaluru
  (-Rs 1.77/order, 45.0 orders/store-night) is ~break-even, Mumbai
  (-Rs 9.41, 40.1) is close, while Hyderabad (-Rs 52.14, 22.6) and
  Gurugram (-Rs 50.65, 23.4) lose heavily. Night AOV varies by under
  Rs 7 across cities; allocated store cost varies Rs 51-102/order.
- **Free delivery creates orders, not profit.** In the 42,000-customer
  experiment (intention-to-treat, customer-level inference), waiving
  the Rs 25 night fee lifts night orders per assigned customer by
  +14.85% (0.7467 vs 0.6501, p < 0.001) with no statistically detectable increase in conversion
  (+0.35pp, p = 0.377); AOV unchanged (+Rs 0.99, p = 0.708). But the selected primary outcome, night
  variable contribution per assigned customer, falls by Rs 12.48 over
  8 weeks (95% CI [-14.16, -10.80]), before fixed store cost.
  Break-even needs roughly a 67% lift.
- **Daytime does not rescue it on current evidence.** Combined
  day+night variable contribution per assigned customer is -Rs 7.47
  (unadjusted p = 0.020, Holm p = 0.102). The daytime estimate is
  positive but uncertain, so a partial offset cannot be ruled out;
  the combined estimate remains negative.
- **The lift fades.** The frequency effect declines significantly
  over 8 weeks (trend -0.0034/week, p < 0.001) and is
  indistinguishable from zero by week 8 — consistent with novelty
  wearing off, without proving the mechanism or permanence.

**Decision:** end universal free night delivery; keep Bengaluru and
Mumbai nights, consolidate or pause Hyderabad and Gurugram nights,
and test targeted alternatives (basket threshold, reduced fee,
near-break-even city) with the primary outcome declared in advance.
See `reports/cfo_memo.md`.

## How the work was done

1. **Data quality and cleaning** (`reports/data_quality_audit.md`):
   340,249 raw rows to 335,647 cleaned rows (316,981 delivered,
   10,005 refund rows, 8,661 cancelled). Refunds are attributed to
   their original delivered order, never counted as orders.
2. **Unit economics** (`reports/unit_economics.md`,
   `reports/business_answers.md`): contribution follows the supplied
   cost sheet exactly — net revenue = 0.22 x (GMV - discount) +
   delivery fee, minus hourly rider cost, Rs 7 packaging and
   allocated night store cost (Rs 2,300 x 896 store-nights =
   Rs 20,60,800, reconciled exactly; there are zero zero-order
   store-nights). Twelve business questions are answered in
   executable SQL with independent Pandas validation.
3. **Experiment** (`reports/experiment_analysis.md`): one selected
   primary outcome (not documented in advance, so no
   advance-declaration claim), exploratory secondaries with
   unadjusted and Holm-adjusted p-values, customer-level bootstrap
   for ratio metrics, and customer-clustered standard errors for the
   weekly trend. Randomisation checks: no sample-ratio mismatch
   (p = 0.339), largest balance |SMD| 0.031, fee compliance 100%.
4. **Dashboard** (`dashboard/app.py`, `reports/dashboard_qa.md`):
   seven tabs over committed extracts generated from the validated
   pipeline; the Experiment tab reads Module 4 results rather than
   recomputing statistics in the app, and the break-even simulator is
   labelled simulation with defaults tied to observed night averages.
5. **Judgment calls** are logged in `reports/ai_judgment_log.md`,
   including audit corrections applied after independent review.
6. **Bonus modules** (`reports/bonus_analysis.md`, report Section 11):
   Bonus 1 daytime behaviour (night users mostly existing daytime
   customers; cohort gaps descriptive/selection, not cannibalisation),
   Bonus 2 4-week forecast (14,176 orders, flat below break-even,
   ~-Rs 3,39,901 projected conditional on unchanged economics/regime),
   Bonus 3 Ask the Data (deterministic rule-based chatbot, no LLM).
   They support and do not change the decision above; the CFO memo is
   unchanged.

## Limitations

- Contribution is not net profit: overheads, marketing, payment fees
  and support costs are excluded; the 22% margin and flat rider rates
  are cost-sheet assumptions.
- If part of the Rs 2,300/store-night cost is sunk rather than
  incremental, the true night loss is smaller; the waiver verdict
  does not depend on it because fixed store cost is excluded from
  the primary outcome.
- Shared store/rider capacity means the readout is waiving for half
  the base; universal rollout at full load could differ.
- Eight weeks cannot measure post-waiver retention or competitor
  response. City experiment segments are exploratory and not powered
  as separate experiments.
- The experiment identifies the waiver's incremental effect only;
  with no no-nights control arm it cannot establish whether launching
  nights itself was profitable.

## Reproduce

See README: cleaning, analytics, experiment and validation scripts in
`src/`, SQL in `sql/`, tests in `tests/` (`python -m pytest tests/ -q`).
Raw competition data and the processed parquet are not committed.

## Final deliverables (Day 5)

- `reports/Zippto_Night_Owl_Analysis.pdf` — full analytical report
  (cover, one-page CFO memo, Sections 3-11 incl. bonus analysis,
  Appendix A with all 12 executable SQL queries, Appendix B metric
  dictionary/methods).
- `reports/CFO_Memo.pdf` — standalone CFO memo, exactly one page.
- Generated by `src/build_report.py` from the validated JSON outputs.
