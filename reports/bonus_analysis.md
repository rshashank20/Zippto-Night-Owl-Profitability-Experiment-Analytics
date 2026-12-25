# Bonus analysis — customer behaviour, demand forecast, Ask the Data

Bonus modules 1–3 for Zippto Night Owl (India AI Open Round 2). These
modules extend the main report; they do **not** change its decision
(end the blanket free-delivery waiver; keep nights selectively). All
numbers below come from the generated outputs named in each section —
`reports/customer_behaviour_results.json`,
`reports/forecast_results.json` / `forecast_results.csv` /
`forecast_validation.csv`, and `src/ask_the_data.py` with
`tests/test_ask_the_data.py` — not from hand calculation.

**Headlines**

- **Bonus 1 (daytime behaviour):** night users are mostly existing
  daytime customers (86.3% also ordered in the daytime after launch),
  but as a self-selected cohort they order less in the daytime than
  day-only customers — and they already did before launch. The gap is
  an extensive-margin/selection pattern, **not evidence of
  cannibalisation** (see the descriptive-vs-causal boundary below).
- **Bonus 2 (forecast):** the next 4 weeks (23 Nov–20 Dec 2026) are
  forecast at **14,176 night orders** in total, roughly flat, at
  31.5–31.8 orders/store-night against 47.2 break-even. Projected
  contribution is about **-Rs 3,39,901** over the 4 weeks if unit
  economics and the current mixed experiment regime continue. Demand
  does not grow into break-even on its own in any city.
- **Bonus 3 (Ask the Data):** a deterministic, rule-based question
  answerer (21 suggested questions, 23 intents including
  `unsupported`/`blocked`). **No LLM, no SQL execution, no eval** —
  every answer is computed from the committed extracts and carries its
  source, definition and uncertainty. 57 test cases cover routing,
  independently recomputed values and safety refusals.

---

## Bonus 1 — Do night users behave differently in the daytime?

Source: `src/customer_behaviour.py` (DuckDB views `sql/01` + `sql/05`),
output `reports/customer_behaviour_results.json`; dashboard extract
`dashboard/data/customer_behaviour.json`.

### Methodology and definitions

- Night = 00:00 ≤ IST < 04:00; daytime = 04:00 ≤ IST < 24:00.
- Launch 28 Sep 2026. Pre window 3 Aug–27 Sep 2026 (56 days), post
  window 28 Sep–22 Nov 2026 (56 days) — equal-length windows either
  side of launch.
- Cohorts are defined by **post-launch** behaviour over all 42,000
  assigned customers: **night user** = ≥1 delivered post-launch night
  order; **day-only** = ≥1 delivered post-launch daytime order and no
  post-launch night order; **neither** = no delivered post-launch order.
- Denominators are cohort customers **including zero-order customers**
  in the period; AOV and contribution/order are ratios of totals.
  Repeat = ≥2 daytime orders in the period.
- Contribution follows the report formula:
  0.22×(GMV−discount) + delivery fee − rider cost(hour) − Rs 7
  packaging − allocated night store cost (Rs 2,300/store-night,
  post-launch night orders only; daytime orders carry none).
- Uncertainty: customer-level bootstrap, 5,000 reps, seed 42,
  percentile 95% CIs, resampling customers within cohort with the same
  customers pre and post. **CIs cover sampling variation only, not
  selection bias.**
- Reconciliation: 316,981 delivered orders, 3 Aug–22 Nov 2026, zero
  outside the two windows, zero pre-launch night orders; cohort
  partition sums to 42,000; post-launch daytime orders 144,383 and
  night orders 29,343 match the main report.

### Cohorts

| Cohort | Customers | Share of assigned | Post night orders | Night orders / customer | With ≥1 post daytime order |
|---|---|---|---|---|---|
| Night user | 8,968 | 21.4% | 29,343 | 3.272 | 7,740 (86.3%) |
| Day-only | 28,612 | 68.1% | 0 | 0 | 28,612 (100%, by construction) |
| Neither | 4,420 | 10.5% | 0 | 0 | 0 (by construction) |

Night users split 4,426 control / 4,542 free-delivery; day-only
14,272 / 14,340; neither 2,204 / 2,216. Night users' post-launch night
contribution averages -Rs 70.42/customer (allocated basis) on
Rs 1,554.43 night GMV/customer. The neither cohort was already the
least engaged before launch (1.255 daytime orders/customer pre), so
its post-launch inactivity is a lifecycle pattern, not a night effect;
it is reported for the partition and excluded from the
night-vs-day-only contrasts.

### Daytime behaviour, pre vs post

Daytime orders/customer, GMV/customer, AOV, contribution/customer,
repeat rate and active share (denominator = cohort customers):

| Period / cohort | Day orders / cust | Day GMV / cust (Rs) | AOV (Rs) | Day contribution / cust (Rs) | Repeat rate | Active share |
|---|---|---|---|---|---|---|
| Pre, night user | 3.454 | 1,991.08 | 576.46 | 336.19 | 69.9% | 86.7% |
| Pre, day-only | 3.730 | 2,152.28 | 576.96 | 363.85 | 74.2% | 89.9% |
| Pre, neither | 1.255 | 721.81 | 575.16 | 121.89 | 33.1% | 62.3% |
| Post, night user | 3.439 | 1,976.54 | 574.72 | 333.88 | 69.4% | 86.3% |
| Post, day-only | 3.968 | 2,283.59 | 575.46 | 385.71 | 80.1% | 100% |
| Post, neither | 0 | 0 | — | 0 | 0% | 0% |

Night-minus-day-only differences with bootstrap 95% CIs:

| Contrast | Day orders / cust | Day GMV / cust (Rs) | AOV (Rs) | Day contribution / cust (Rs) | Repeat rate (pp) | Active share (pp) |
|---|---|---|---|---|---|---|
| Pre-launch gap | -0.276 [-0.349, -0.205] | -161.20 [-204.49, -118.49] | -0.50 [-4.00, 2.97] | -27.66 [-35.23, -20.29] | -4.3 [-5.3, -3.2] | -3.2 [-4.0, -2.4] |
| Post-launch gap | -0.529 [-0.601, -0.456] | -307.04 [-349.37, -262.39] | -0.73 [-4.16, 2.70] | -51.83 [-59.22, -44.05] | -10.7 [-11.8, -9.7] | -13.7 [-14.4, -13.0] |
| Descriptive diff-in-diff | -0.253 [-0.316, -0.188] | -145.84 [-185.28, -104.82] | -0.23 [-5.06, 4.53] | -24.17 [-31.16, -16.90] | -6.5 [-7.7, -5.3] | -10.5 [-11.4, -9.6] |

Reading: daytime AOV is essentially identical in both cohorts pre and
post (every AOV CI includes zero), so all gaps are **frequency**, not
basket size. Contribution per daytime order also barely differs
(pre -Rs 0.20, post -Rs 0.12, diff-in-diff +Rs 0.09; all CIs include
zero).

### The extensive-margin check (why the headline gap misleads)

Day-only customers have a post-launch daytime order **by definition**
(active share 100%), while 13.7% of night users have none. Conditioning
on ≥1 post daytime order removes that mechanical advantage:

| Among daytime-active customers | Pre: night vs day-only | Post: night vs day-only |
|---|---|---|
| Day orders / active customer | 3.984 vs 4.151 (diff -0.167) | 3.985 vs 3.968 (diff +0.016) |
| Day GMV / active customer (Rs) | 2,296.59 vs 2,394.75 (diff -98.16) | 2,290.14 vs 2,283.59 (diff +6.55) |
| Day contribution / active customer (Rs) | 387.77 vs 404.84 (diff -17.07) | 386.85 vs 385.71 (diff +1.14) |
| Repeat rate among active | 80.6% vs 82.5% (diff -1.9pp) | 80.4% vs 80.1% (diff +0.3pp) |

So among customers who order in the daytime at all, night users order
just as often and spend just as much as day-only customers after
launch. The headline post gap is the extensive margin (who is
daytime-active), not lower intensity. Night users' **own** daytime
frequency is essentially flat pre→post (-0.015 orders/customer, 95% CI
[-0.069, 0.041]; contribution/customer -Rs 2.30 [-8.46, 3.90]). The
day-only cohort's rise (+0.238 orders/customer) is expected from
conditioning on post-launch daytime activity. Weekly post-launch gaps
are stable (-0.057 to -0.072 daytime orders/customer/week) with no
widening trend, and the pre-launch weekly gap was already about
-0.03 to -0.04/week.

### Selection bias: descriptive, not causal

Cohort membership is defined by post-launch night ordering, so the
cohorts are **self-selected**. Anything that predicts choosing to order
at night and also predicts daytime frequency (tenure, lifecycle stage,
household routine, prior engagement) confounds the contrast, and
conditioning on post-launch behaviour can itself induce bias. The
pre-launch gaps prove the cohorts were not comparable at baseline:
night users already ordered 0.276 fewer daytime orders/customer before
nights existed. Diff-in-diff removes a fixed level difference but does
**not** remove selection on post-launch behaviour or differential
trends, so the -0.253 diff-in-diff must not be quoted as
cannibalisation caused by night ordering or by the launch. A negative
diff-in-diff can arise with zero cannibalisation (e.g. regression to
the mean plus the mechanical extensive-margin asymmetry above).

The causal daytime-spillover question that *can* be answered is about
the fee waiver, from the randomised experiment (per assigned customer,
both arms had night service): daytime orders/assigned +0.033
[-0.026, 0.091], p=0.275 (Holm 0.826); daytime contribution/assigned
+Rs 5.01 [-1.07, 11.09], p=0.106 (Holm 0.425) — positive but uncertain.
Combined day+night variable contribution is -Rs 7.47/assigned
[-13.77, -1.16], unadjusted p=0.020, Holm p=0.102; that combined figure
already nets any daytime offset against the night variable loss
(-Rs 12.48), so the daytime term must not be added a second time. The
experiment does not identify the effect of launching night service
itself (no no-nights arm), and neither does Bonus 1.

**Implication:** night users are largely existing daytime customers
(86.3% overlap), not a separate segment, and there is no descriptive
sign that daytime-active night users cut back their daytime ordering.
That supports keeping nights as a retention/convenience service where
density works, but it is not causal proof of a halo effect.

---

## Bonus 2 — 4-week night-demand forecast

Source: `src/demand_forecast.py`, outputs
`reports/forecast_results.json`, `reports/forecast_results.csv`
(daily + weekly rows), `reports/forecast_validation.csv`; dashboard
extract `dashboard/data/forecast.json`.

### Methodology

- History: 56 nights, 28 Sep–22 Nov 2026, 29,343 night orders
  (daily means: Bengaluru 179.8, Mumbai 160.2, Gurugram 93.6,
  Hyderabad 90.4, overall 524.0 orders/night).
- Forecast horizon: 4 weeks, 23 Nov–20 Dec 2026, per city; overall is
  the bottom-up sum of selected city forecasts.
- Candidate models per city: historical average, seasonal naive
  (same weekday last week), simple exponential smoothing (SES), Holt
  linear trend, day-of-week regression.
- Selection rule (stated in the module docstring before results):
  lowest rolling-origin backtest WAPE per city. Backtest: train on
  28/35/42/49 nights, forecast the next 7, refit and re-tune at each
  origin, train strictly before test (28 forecast days per model).
- Prediction intervals are residual-based: point ± z × backtest RMSE
  of the selected model × sqrt(ceil(h/7)); weekly bounds are calibrated
  on backtest weekly-total errors and widened by sqrt(week); overall
  daily bounds sum the city bounds.
- Projected contribution holds variable contribution/order and the
  Rs 2,300/store-night fixed cost at historical unit economics
  (overall variable Rs 48.71/order; break-even 47.2
  orders/store-night).
- **Regime assumption:** the current mixed experiment regime (waiver
  for the treatment arm only) and unchanged unit economics continue.

### Model comparison (rolling-origin backtest, 28 forecast days)

WAPE % by city and model (selected model in bold); full MAE/RMSE/bias
in `reports/forecast_validation.csv`:

| City | Hist. average | Seasonal naive | SES | Holt | Day-of-week regr. | Selected |
|---|---|---|---|---|---|---|
| Bengaluru | 7.26 | 8.59 | **6.05** (alpha 0.20) | 6.20 | 6.72 | SES |
| Mumbai | **7.57** | 8.58 | 7.68 (alpha 0.05) | 14.75 | 9.18 | Historical average |
| Gurugram | 6.92 | 9.12 | **6.89** (alpha 0.05) | 17.26 | 8.13 | SES |
| Hyderabad | 9.45 | 10.40 | 9.16 (alpha 0.15) | 10.82 | **8.95** | Day-of-week regression |

Selected-model backtest detail: Bengaluru SES MAE 10.46, RMSE 13.41,
bias -0.00%; Mumbai historical average MAE 11.95, RMSE 15.27, bias
+2.10% (it over-forecast in backtest — treat Mumbai's point forecast
as mildly optimistic); Gurugram SES MAE 6.32, RMSE 8.10, bias +1.91%;
Hyderabad day-of-week regression MAE 7.83, RMSE 9.23, bias -3.75%.
Holt is unstable on 56 nights: worst or near-worst everywhere (WAPE
14.75% Mumbai, 17.26% Gurugram; bias -8.73% and -9.41%), so trend
extrapolation is not trusted here. At overall level, bottom-up SES
would give WAPE 3.51% and direct overall SES 3.31%, but the committed
overall forecast is the sum of per-city selected models, which keeps
city density decisions consistent.

### Forecast vs break-even (baseline, per week)

| City (model) | Forecast orders/wk | Orders/store-night | Break-even | Gap vs break-even | Projected contribution/wk (Rs) |
|---|---|---|---|---|---|
| Bengaluru (SES) | 1,221 | 43.6 | 46.6 | -6.4% | -4,115 |
| Mumbai (hist. avg) | 1,122 | 40.1 | 47.9 | -16.4% | -10,553 |
| Gurugram (SES) | 640 | 22.9 | 48.2 | -52.6% | -33,890 |
| Hyderabad (DOW regr.) | 580 → 544 (wks 1–4) | 20.7 → 19.4 | 46.3 | -55.3% → -58.0% | -35,618 → -37,372 |
| **Overall (bottom-up)** | **3,562 → 3,526** | **31.8 → 31.5** | **47.2** | **-32.7% → -33.3%** | **-84,115 → -85,835** |

4-week totals: **14,176 orders**, projected contribution
**-Rs 3,39,901** (Bengaluru -Rs 16,460; Mumbai -Rs 42,211; Gurugram
-Rs 1,35,560; Hyderabad -Rs 1,45,979). SES/historical-average point
forecasts are flat by construction; Hyderabad's day-of-week regression
drifts down slightly. No city reaches break-even density in any week
on the baseline.

### Prediction intervals and scenarios (conditional, not guarantees)

Overall weekly approximate heuristic residual-based intervals (nominal 80%; coverage not empirically validated) widen from [3,466, 3,658]
orders in week 1 to [3,334, 3,718] in week 4 (nominal 95%, also heuristic and not coverage-validated: [3,415, 3,708] to
[3,233, 3,820]). Columns `pi80_*`/`pi95_*` in `forecast_results.csv` are these approximate heuristic residual-based bounds at nominal 80%/95% levels; coverage is not empirically validated. Scenarios are defined off the nominal-80% heuristic interval and are
**conditional on unchanged unit economics and the current regime**:

| 4-week scenario | Orders | Orders/store-night | Projected contribution (Rs) |
|---|---|---|---|
| Pessimistic (nominal-80% heuristic interval low) | 13,586 | 30.3 | -3,68,621 |
| Baseline | 14,176 | 31.6 | -3,39,901 |
| Optimistic (nominal-80% heuristic interval high) | 14,765 | 33.0 | -3,11,180 |

Even the optimistic scenario stays far below break-even density
overall. Per city, only Bengaluru's optimistic case approaches
break-even (46.2 vs 46.6 orders/store-night over 4 weeks, projected
-Rs 2,179); Mumbai optimistic is 42.9 vs 47.9 (-Rs 26,926), and
Gurugram/Hyderabad remain at roughly half of break-even in every
scenario.

### Waiver-regime caveat

History mixes both experiment arms. Using the experiment's +14.85%
treatment order lift and the 50.2% treatment share of assigned
customers as a demand sensitivity only: removing the waiver for
everyone implies about **-6.9%** night demand (≈13,191 orders over
4 weeks); extending it to everyone implies about **+6.9%**
(≈15,151 orders). This assumes the lift persists at scale, no
spillovers, and that assigned-arm mix approximates order mix; fee and
contribution effects are excluded. It is a sensitivity, not a
forecast — and even +6.9% demand would not close the density gap
outside Bengaluru, while the experiment shows the waiver itself loses
variable contribution.

### Limitations

Only 56 nights of history; no festival/holiday, weather, marketing or
competitor effects are modelled. The backtest observes 7-day horizons;
weeks 2–4 extrapolate the same models with intervals widened by
sqrt(week) as an assumption. Scenarios are conditional on the nominal-80% heuristic interval
interval and unchanged unit economics — not guarantees. Projected
contribution holds variable contribution/order and fixed store cost at
historical levels.

**Implication:** waiting does not fix nights. The forecast reinforces
the main decision — end the blanket waiver, grow Bengaluru/Mumbai
density actively, and pilot consolidation in Gurugram/Hyderabad —
because baseline demand is flat and below break-even everywhere.

---

## Bonus 3 — Ask the Data (deterministic chatbot)

Source: `src/ask_the_data.py` (identical copy at
`dashboard/ask_the_data.py` for Streamlit Cloud, kept in sync by test),
tests in `tests/test_ask_the_data.py`.

### Architecture

Question → intent matching (ordered keyword/regex rules + city
extraction with aliases such as BLR/Bangalore, Gurgaon, Hyd, Bombay)
→ deterministic computation from the committed extracts → answer dict
`{answer, interpretation, source, definition, uncertainty, mode,
intent, values}`. Every answer states where its numbers came from,
how the metric is defined, and what is uncertain about it.

- **21 suggested questions** and **23 intents** (21 answerable intents
  plus `unsupported` and `blocked`): night profitability, worst margin
  city, largest total loss city, why nights lose money (waterfall),
  free-delivery conversion / profitability / AOV-frequency, break-even
  density, night users' daytime behaviour (Bonus 1), 4-week forecast
  (Bonus 2), refund rate by city, CFO next steps, day-vs-night AOV,
  on-time rate, repeat rate, order totals, contribution per order,
  novelty/decay, combined day+night effect, Hyderabad vs Gurugram,
  store-night cost.
- Data sources are read-only: the committed order extract parts
  (`dashboard/data/orders_since_launch_part*.csv`), the experiment
  results JSON, and — when present — the Bonus 1/2 extracts
  (`dashboard/data/customer_behaviour.json`,
  `dashboard/data/forecast.json`). If an optional extract is absent,
  the relevant intent answers "not yet available" instead of inventing
  numbers from a different definition.
- Contribution uses the same definition as the dashboard and report:
  net revenue − rider cost − Rs 7 packaging − allocated store cost.

### Disclosure: deterministic, not an LLM

The chatbot is **rule-based and deterministic: no LLM, no eval, no SQL
execution anywhere in the module** (stdlib `csv`/`json`/`re` only).
The same question always returns the same answer, and numbers are
computed from the extracts at answer time rather than generated. The
trade-off is coverage: only questions matching a known intent are
answered. Unsupported questions get a clear refusal with suggested
alternatives — numbers are never guessed.

### Safety

SQL/prompt-injection-style input is blocked before any data access
(defence-in-depth, since nothing is executed anyway): DDL/DML patterns
(`DROP TABLE`, `DELETE FROM`, `UNION SELECT`, `'; DROP ...`),
`or 1=1`, instruction-override and prompt/secret-extraction attempts
("ignore previous instructions…", "reveal your system prompt", API-key
requests), jailbreak phrasing, and `eval(`/`exec(`/`os.system(` calls.
Blocked input returns a read-only refusal explaining that no SQL is
executed and no prompts/keys are revealed.

### Example answers (from the extracts)

- "Is Night Owl profitable?" → No: night contribution -Rs 21.52/order
  vs day +Rs 97.17/order since launch, with source/definition attached.
- "Which city has the worst night margin per order?" → Hyderabad
  (-Rs 52.14/order), kept distinct from "largest total night loss"
  → Gurugram.
- "Do night users also order in the daytime?" → Yes, 86.3% of night
  users (7,740 of 8,968) also ordered in the daytime after launch,
  with the explicit caveat that cohort contrasts are descriptive, not
  causal.
- "What is the 4-week forecast?" → weekly orders, density vs
  break-even and projected contribution from the Bonus 2 extract
  (14,176 orders, about -Rs 3,39,901 projected), with the 56-nights /
  regime caveats.
- "Did free delivery increase conversion?" → +0.35pp, not statistically
  detectable, from the experiment results — wording checked by test so
  it never claims "no effect" or "new buyers".

### Test results

`tests/test_ask_the_data.py`: **57 test cases** (21 test functions,
including parametrised routing/safety cases), all passing together
with the Bonus 1/2 suites (80 tests across
`test_ask_the_data.py`, `test_customer_behaviour.py`,
`test_forecast.py`). Coverage includes: answer schema and mode string
("deterministic rule-based (no LLM)"); all 21 suggested questions
routing to a real intent; 25 representative question→intent routings;
values recomputed independently from the extracts with Pandas (not
copied from the module) for profitability, worst-vs-largest-loss,
waterfall components summing to the gap, break-even, refund rates,
AOV/on-time/repeat, city contribution, Hyderabad-vs-Gurugram and the
experiment headlines; combined-effect/novelty wording (Holm p=0.102,
positive-but-uncertain daytime); graceful degradation when optional
extracts are absent and correct use when present; 10 blocked
injection/SQL questions; unsupported-question refusals; a source scan
asserting no `eval(`/`exec(`/SQL execution; and the dashboard copy
being byte-identical and self-contained.

One known precision note: per-order allocations in the committed
extract are rounded, so chatbot totals can differ from the report by
a few rupees; the store-night-cost answer discloses this in its
uncertainty field.

### Limitations

Intent coverage is finite by design — paraphrases outside the rules
are refused rather than answered approximately. Answers inherit the
extracts' scope (since-launch delivered orders; experiment ITT scope)
and cannot answer questions needing raw data, other periods, or causal
claims the underlying analyses do not support.

---

## What the bonus modules do and do not change

- They **support** the main decision: daytime-active night users show
  no descriptive daytime cutback (Bonus 1), forecast demand stays
  below break-even without action (Bonus 2), and the findings are
  queryable with sources attached (Bonus 3).
- They do **not** identify the causal effect of launching nights,
  prove a halo/cannibalisation effect, or make the waiver profitable;
  the CFO memo and its recommendation are unchanged.
- Reproduce: `python src/customer_behaviour.py`,
  `python src/demand_forecast.py`, then
  `python -m pytest tests/test_customer_behaviour.py tests/test_forecast.py tests/test_ask_the_data.py -q`.
  Notebooks: `notebooks/05_customer_behaviour.ipynb`,
  `notebooks/06_demand_forecasting.ipynb`. SQL: `sql/05_customer_behaviour.sql`.
