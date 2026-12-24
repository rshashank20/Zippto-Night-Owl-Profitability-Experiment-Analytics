# Zippto Night Owl dashboard — QA report (Day 4 audit fixes)

Date: 24 Dec 2026. Scope: 7 independent-audit fixes to the existing
5-tab dashboard. Design, palette, KPI cards and validated analytical
results preserved; no new features; no forecasting/chatbot.

## Fixes applied

1. **Simulator reset** — reset now uses `st.button(..., on_click=
   _reset_simulator, args=(_sim_defaults,))`. No direct mutation of
   instantiated widget state, no manual rerun. Defaults refresh before
   widget instantiation when the city/week scope changes.
2. **Actual discount + delivery fee in extract** —
   `src/build_analytics.py` compact extract now includes
   `ROUND(discount, 2)` and `ROUND(delivery_fee, 2)`; parts
   regenerated reproducibly (173,726 rows, 6 parts). Estimated-fee /
   zero-discount simulator baseline removed. Night averages from the
   extract: discount ₹10.84/order, delivery fee ₹11.58/order; per-order
   identity `0.22×(GMV−discount)+fee = net_revenue` holds within
   2dp rounding (max residual < ₹0.02, test-enforced).
3. **Dynamic orders/store-night** — computed as night orders in the
   selected city/week scope ÷ complete store-night calendar
   (calendar nights in selected weeks × 4 night-enabled stores per
   selected city), including zero-order store-nights. No hardcoded
   value in app code. Full scope: 29,343 ÷ (56 × 16) = 32.75.
   Overview actual-vs-break-even uses the same city/week scope
   (experiment-group filter ignored, as labelled).
4. **Simulator defaults reconcile** — defaults are observed night
   averages in simulator scope (selected cities/weeks; day/night and
   experiment-group filters ignored so fixed store cost spreads over
   all night orders; scope explained in the simulator caption).
   Full scope: AOV ₹475.08, discount ₹10.84, fee ₹11.58, rider
   ₹58.00, orders/store-night 32.75, fixed ₹2,300 →
   simulated contribution **−₹21.52/order**, matching observed night
   contribution **−₹21.52/order** (difference < ₹0.01; extract 2dp
   rounding). Simulated break-even volume 47.2 orders/store-night.
5. **Functional tests** — `tests/test_dashboard_qa.py` (7 tests):
   extract discount/fee + net-revenue identity, simulator default
   reconciliation, dynamic store-night scope, simulator reset via
   button click (AppTest), combined filters (cities + band + group +
   weeks, simulator scope verified numerically), empty selection
   (warning shown, no exception), store drill-down (multiselect
   present, subset selection runs clean).
6. **QA report + screenshots** — this file; updated screenshots of
   all 5 tabs in light and dark under `reports/screenshots/` in the
   project ZIP (full-page captures; below-fold charts included).
7. **Public deployment** — public URL
   https://zippto-night-owl-profitability-experiment.streamlit.app/
   serves the previously committed dashboard and was verified loading
   publicly without login earlier on 24 Dec 2026. **This Day 4 build
   is not yet deployed**: it is uncommitted pending review approval,
   so the public URL does not yet show the Experiment tab/simulator
   fixes. After commit + push, Streamlit Community Cloud redeploys
   automatically and the URL must be re-verified in an incognito
   window before claiming the new version live.

## Test results

- Full pytest suite: **56/56 passed** (49 previous + 7 new dashboard
  QA tests).
- AppTest: 0 exceptions across default, combined-filter, empty-city
  and store-drill-down runs; simulator reset click verified.
- Headlines unchanged after extract regeneration: night −₹21.52/order
  (29,343 orders), day +₹97.17/order (144,383 orders).

## Reconciliation

| Check | Simulated/default | Observed | Diff |
|---|---|---|---|
| Night contribution/order (full scope) | −₹21.52 | −₹21.52 | < ₹0.01 |
| Orders/store-night (full scope) | 32.75 | 29,343/(56×16)=32.75 | 0 |
| Break-even volume | 47.2 | 47.2 (Module 2) | ~0 |
