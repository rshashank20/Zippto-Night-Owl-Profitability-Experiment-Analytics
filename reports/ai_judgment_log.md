# AI judgment log (genuine findings only)

Decisions where the analysis, not the brief, determined the treatment:

1. **Zero-order store-nights: none exist.** The brief emphasised
   including them; checking the calendar (56 nights x 16 stores = 896
   store-nights) showed every store-night occupied (min 10 orders).
   The SQL still carries unallocated-cost machinery so aggregates stay
   correct if the window changes, and the report states the finding
   instead of assuming empty nights drag the margin.
2. **Last complete night derived, not assumed.** Delivered data ends
   22 Nov 23:59 IST; 23 Nov contains only refund rows. Counting 23 Nov
   as a store-night would add Rs 36,800 of cost with no orders, so the
   calendar ends 22 Nov (56 nights, exactly 8 weeks).
3. **Refunds kept out of the primary margin.** The cost-sheet formula
   does not mention refunds, so the headline follows it exactly and
   refund adjustment is a labelled sensitivity (-Rs 24.36 night vs
   -Rs 21.52 primary). Silently netting refunds would have changed the
   official answer without authority.
4. **04:00-05:59 rider band never paid.** No delivered orders exist in
   those hours in 16 weeks, so the Rs 42 early-morning rate is dead
   weight in the cost sheet; day rider average (Rs 34.81) is driven by
   the 22:00-23:00 Rs 42 band instead.
5. **City gap is density, not demand quality.** Night AOV varies by
   under Rs 7 across cities while allocated store cost per order varies
   Rs 51-102; reporting city margins without orders/store-night would
   have misdiagnosed Hyderabad/Gurugram as weak-basket cities.
6. **Sequential counting trap (Module 1, carried forward).** 917 raw
   test rows but only 900 removed after dedupe (17 were duplicate
   copies); the same care applies here - refund rows (10,005) are never
   counted as orders, and experiment denominators include assigned
   users with zero night orders.
7. **Independent audit fixes (genuine review findings, applied).**
   (a) Q10/Q11 were hardcoded literals copied from the Module 1 audit
   JSON; they are now executable DuckDB queries against raw
   `data/raw/orders.csv` (duplicate excess = rows - distinct
   `order_id`; UTC rows = `created_at` ending in `Z`), with matching
   independent Pandas validation. Values unchanged (3,702; 102,224).
   (b) The waterfall's Rs 3.42 delivery-fee gap was labelled as the
   free-delivery experiment's effect; it is only the observed average
   day-vs-night fee difference (day Rs 15, night control Rs 25, night
   treatment Rs 0), so causal waiver conclusions are now explicitly
   reserved for Module 4. Numbers unchanged.
   (c) The dashboard repeat-rate KPI always used night orders even
   under a day-only filter; it now uses all orders in the active
   filter context (day-only 80.20%, night-only 85.72%), with the Q8
   night repeat metric retained separately.
   (d) Q12 orders per assigned user was displayed at 2dp (0.75/0.65),
   hiding the lift's basis; the generated report now shows 4dp
   (0.7467/0.6501).

8. **Module 4 primary outcome excludes allocated fixed store cost.**
   The waiver does not cause the Rs 2,300/store-night cost, so the
   primary outcome is variable contribution per assigned customer;
   accounting contribution (with allocation) is reported alongside.
   Allocation spreads one fixed total over orders, so the group that
   orders more mechanically bears more of it - treating that as a
   waiver cost would double-count a sunk shared cost.
9. **Demand lift is repeat frequency, with no statistically detectable increase in conversion, and it decays.**
   Overall night conversion does not differ significantly between
   groups while orders per assigned customer rise, and the weekly
   effect falls to about zero by week 8 (treatment-by-week interaction
   with customer-clustered SEs). Reporting only the pooled +14.85%
   lift would have hidden both facts; the novelty verdict rests on the
   interaction test, not on weekly significance flips.
10. **Balance judged by SMD, not p-values.** Two pre-launch covariates
    are nominally significant (pre-launch conversion, tenure) at
    n=42,000, but every |SMD| is <= 0.031, so no adjustment was made;
    claiming imbalance from p alone - or perfect randomisation from
    p > 0.05 - would both mislead.
11. **Module 4 audit corrections (independent review).** (a) Combined
    day+night variable contribution per assigned customer was added as
    an exploratory secondary (excluding allocated fixed store costs);
    the daytime estimate is positive but uncertain, so earlier wording
    implying a zero daytime effect was replaced — a partial offset cannot
    be ruled out, while the combined variable estimate remains
    negative. (b) The novelty claim was narrowed: the interaction test
    shows a declining treatment effect and week 8 is statistically
    indistinguishable from zero; that does not prove a novelty
    mechanism or permanent disappearance. (c) The primary outcome is
    now called the "selected" primary outcome, since it was not
    documented in advance. (d) Relative lifts are shown where the
    control baseline is positive and material (including the primary
    outcome) and suppressed only for negative/near-zero bases; Holm
    adjustment was recalculated including the new secondary, with
    adjusted and unadjusted significance distinguished throughout.

12. **Dashboard Day 4: no recomputed statistics in the app.** The
    Experiment tab reads a generated extract of Module 4 results
    (`src/build_dashboard_experiment_extract.py`) and the methodology
    expander reads a generated extract of the audited reports, so the
    deployed dashboard cannot drift from the validated numbers or
    carry hardcoded headlines. The experiment readout keeps its fixed
    intention-to-treat scope under global order filters (only the
    exploratory city segments follow the city filter), and the
    break-even simulator is labelled simulation with defaults tied to
    observed night averages.

13. **Dashboard audit fixes: actual simulator inputs.** Independent
    review found the break-even simulator used an estimated delivery
    fee, a zero-discount baseline and a hardcoded orders/store-night
    value, and reset widget state directly. The extract now carries
    actual discount and delivery_fee (regenerated by
    `src/build_analytics.py`), orders/store-night is computed from
    the selected city/week scope over the complete store-night
    calendar, defaults reconcile with observed night contribution,
    and reset uses an `on_click` callback. Functional tests cover
    reset, combined filters, empty selections and store drill-down;
    see `reports/dashboard_qa.md`.

14. **Final report generation (Day 5).** `src/build_report.py` reads the
    validated JSON outputs (business answers, data-quality counts, unit
    economics, experiment results) and the SQL file directly, so PDF
    numbers/charts cannot be hand-typed into drift. Every PDF page was
    rendered and visually inspected; fixes applied for bold-font mapping,
    p-value column wrapping, chart legend overlap and screenshot aspect
    ratio. CFO memo is generated from the same source for page 2 of the
    report and the standalone one-page PDF.

15. **Bonus development checks (Bonus 1: selection-bias trap).** The
    headline post-launch daytime gap (night users 3.439 vs day-only
    3.968 orders/customer) and the descriptive diff-in-diff (-0.253)
    look like cannibalisation, but cohorts are defined by post-launch
    night ordering: night users already ordered less in the daytime
    before launch (-0.276), day-only customers are daytime-active by
    construction (100% vs 86.3%), and among daytime-active customers
    the post gap vanishes (3.985 vs 3.968). Wording was locked to
    descriptive/selection language everywhere (report, dashboard
    extract, chatbot answer); the causal daytime claim stays with the
    randomised waiver contrast, and diff-in-diff is never labelled a
    launch or cannibalisation effect.
16. **Bonus development checks (Bonus 2: Holt instability, Mumbai
    bias).** Holt trend extrapolation was unstable on 56 nights —
    worst backtest WAPE in Mumbai (14.75%, bias -8.73%) and Gurugram
    (17.26%, bias -9.41%) — so no city selected it and no trend-growth
    story is told. Mumbai's selected historical average over-forecast
    in backtest (bias +2.10%), so its point forecast is flagged as
    mildly optimistic rather than presented as neutral. Model
    selection used the pre-stated lowest-WAPE rule, scenarios are
    labelled conditional on the nominal-80% heuristic interval and unchanged regime,
    and the waiver sensitivity is demand-only, not a forecast.
17. **Bonus development checks (Bonus 3: deterministic, not an LLM).**
    Ask the Data is rule-based intent matching over the committed
    extracts — no LLM, no SQL execution, no eval — and is disclosed as
    such in the dashboard, report and README so it is not mistaken for
    a generative chatbot. Unsupported questions are refused with
    suggestions instead of guessed, SQL/prompt-injection input is
    blocked before data access, and missing Bonus 1/2 extracts degrade
    to "not yet available" rather than substituted numbers. Per-order
    allocations in the committed extract are rounded, so chatbot
    totals can differ from the report by a few rupees; the affected
    answer discloses this instead of hiding it.

18. **Day 6 audit corrections (labelling and presentation).** Forecast
    intervals were relabelled everywhere (report, dashboard, chatbot,
    docs) as approximate heuristic residual-based intervals at nominal
    80%/95% levels whose coverage has not been empirically validated;
    earlier wording implied validated prediction-interval coverage.
    The mixed-unit experiment forest chart was split into monetary (₹)
    and non-monetary panels, and table column widths/formats fixed so
    monetary values no longer wrap mid-number. No analytical results
    changed; the editorial redesign was not applied, per the author's
    decision to keep the previous layout.
