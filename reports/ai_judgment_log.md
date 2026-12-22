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
