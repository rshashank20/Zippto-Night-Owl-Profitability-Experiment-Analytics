# Zippto Night Owl - unit economics (since launch, 28 Sep-22 Nov 2026)

## Headline

**Night orders lose money; day orders are strongly contribution-positive.**

| Band | Orders | AOV (GMV) | Net revenue/order | Contribution/order | Contribution total |
|---|---:|---:|---:|---:|---:|
| Night (00:00-04:00 IST) | 29,343 | Rs 475.08 | Rs 113.71 | **-Rs 21.52** | **-Rs 6,31,513** |
| Day | 144,383 | Rs 575.30 | Rs 138.99 | **+Rs 97.17** | **+Rs 1,40,30,314** |

Primary formula is the exact cost sheet: net revenue =
0.22 x (GMV - discount) + delivery fee; contribution = net revenue -
hourly rider cost - Rs 7 packaging - allocated night store cost.
Refunds are **not** in the primary formula (see sensitivity below).

## Night store cost and zero-order store-nights

- Calendar: 2026-09-28 to 2026-11-22 inclusive = **56 complete nights**
  (delivered data ends 22 Nov 23:59 IST, so that date's 00:00-04:00
  window is complete; 23 Nov has only refund rows and is excluded).
- 16 night-enabled stores (4 per city) x 56 nights = **896 store-nights**
  x Rs 2,300 = **Rs 20,60,800** fixed cost.
- Occupied store-nights allocate Rs 2,300 across that store-night's
  delivered night orders. Zero-order store-nights would stay unallocated
  in the order view and be subtracted in aggregate margins, so the
  calendar total is counted exactly once either way.
- **Actual finding: there are zero zero-order store-nights.** Every
  night store took orders every night (min 10 orders in a store-night,
  Gurugram; city averages below). Allocated = Rs 20,60,800,
  unallocated = Rs 0, reconciliation exact. The zero-order machinery is
  still in the SQL so the method is correct if the window changes.
- Segmented/hourly reporting note: hourly and city night margins use the
  allocated-per-order basis; if unallocated zero-order cost existed it
  would appear only in the aggregate night/city totals, not smeared
  across hours, because a zero-order store-night has no hour to attach to.

## City profitability (contribution per order)

| City | Night orders | Night Rs/order | Day orders | Day Rs/order | Night orders/store-night |
|---|---:|---:|---:|---:|---:|
| Bengaluru | 10,070 | -1.77 | 48,679 | +96.98 | 45.0 |
| Mumbai | 8,973 | -9.41 | 44,353 | +97.14 | 40.1 |
| Gurugram | 5,239 | -50.65 | 25,770 | +97.63 | 23.4 |
| Hyderabad | 5,061 | -52.14 | 25,581 | +97.14 | 22.6 |

Day economics are near-identical across cities. Night losses reflect
insufficient order **density** as the largest driver (smaller baskets and higher rider costs also contribute): night AOV differs by under Rs 7
across cities, but Bengaluru/Mumbai spread the same Rs 5,15,200 city
store cost over roughly double the night orders of Gurugram/Hyderabad.
Allocated store cost per night order: Bengaluru Rs 51.16, Mumbai
Rs 57.42, Gurugram Rs 98.34, Hyderabad Rs 101.80.
**Worst city: Hyderabad, -Rs 52.14 per night order.**

## Waterfall: why night trails day by Rs 118.70/order

| Component (Rs/order) | Night | Day | Gap |
|---|---:|---:|---:|
| Goods margin 22% of GMV | +104.52 | +126.57 | -22.05 (lower AOV) |
| Discount drag | -2.38 | -2.58 | +0.20 |
| Delivery fee | +11.58 | +15.00 | -3.42 (observed avg fee difference) |
| Rider | -58.00 | -34.81 | -23.19 (night premium) |
| Packaging | -7.00 | -7.00 | 0 |
| Night store allocation | -70.23 | 0 | -70.23 |
| **Contribution** | **-21.52** | **+97.17** | **-118.70** |

The store allocation is 59% of the gap; rider premium 20%; lower basket
19%. Discounts partly offset the gap: a favourable Rs 0.20/order discount difference (drag Rs 2.38 night vs Rs 2.58 day).

Delivery-fee caution: the Rs 3.42 gap is only the **observed difference
between average daytime and nighttime delivery fees**, not the causal
cost of the free-delivery waiver. The fee structure is Rs 15 for every
day order, Rs 25 for night control orders and Rs 0 for night
free-delivery (treatment) orders, so the night average (Rs 11.58) mixes
a higher control fee with the waiver and with the treatment share of
night orders. What the waiver itself costs or earns is a causal
experiment question and is reserved for Module 4; nothing in this
waterfall should be read as the waiver's effect.

## Hourly margin

Night hours are uniformly negative on the allocated basis
(00:00 -Rs 21.24, 01:00 -Rs 21.84, 02:00 -Rs 21.55, 03:00 -Rs 21.68)
because AOV, fee and rider cost barely move across the night; volume
does (12,281 orders at 00:00 falling to 2,963 at 03:00). Day hours earn
Rs 96.6-99.3/order, dipping to ~Rs 89.6-90.6 at 22:00-23:00 when the
rider cost steps up to Rs 42. There are **no delivered orders at
04:00-05:59** in the whole dataset, so the Rs 42 early-morning rider
band is never actually paid.

## Fixed vs variable (night, since launch)

| | Rs |
|---|---:|
| Net revenue | 33,36,582 |
| Rider (variable) | -17,01,894 |
| Packaging (variable) | -2,05,401 |
| Pre-store contribution | +14,29,287 (Rs 48.71/order) |
| Store cost (fixed) | -20,60,800 |
| **Night contribution** | **-6,31,513** |

Each night order contributes +Rs 48.71 before store cost, so nights are
not hopeless per order - they are under-dense against a fixed cost.

## Break-even

- Break-even density = 2,300 / 48.71 = **47.2 night orders per
  store-night**; actual = **32.7**. Night volume must rise ~44% at
  current per-order economics, with no extra stores.
- By city (break-even vs actual orders/store-night): Bengaluru 46.6 vs
  45.0 (nearly there), Mumbai 47.9 vs 40.1, Gurugram 48.2 vs 23.4,
  Hyderabad 46.3 vs 22.6 (needs roughly double).
- Equivalently, closing the gap needs +Rs 21.52/order: e.g. a night
  delivery fee ~Rs 21.52 higher on average, or AOV ~Rs 98 higher at 22%
  margin, or store cost cut to ~Rs 1,595/store-night, or a mix.
  Consolidating Gurugram/Hyderabad nights into fewer stores attacks the
  fixed cost directly: halving their night stores halves that fixed
  cost if volume holds.

## Refund-adjusted sensitivity (not the primary answer)

The cost sheet formula does not mention refunds. As a sensitivity,
removing refunded GMV from the margin base
(0.22 x (GMV + refund_GMV - discount) + delivery fee; discount/fee left
as charged because refund rows carry 0/0; refunds attributed to the
original order) gives night **-Rs 24.36/order** and day
**+Rs 94.88/order**. Conclusion unchanged; night refund rate is higher
(2.72% of GMV vs 1.81% day), so refunds widen the gap by ~Rs 0.55/order
relative to day. Assumption flagged: if delivery fees were also refunded
on full refunds (only 66 of 10,005), the effect is negligible.

## Recommendation (updated after Module 4 experiment readout)

Do not judge nights as one block. Bengaluru is ~break-even and Mumbai
close; keep both and push density through operations and pricing, not
through universal free delivery. The Module 4 experiment readout
(`reports/experiment_analysis.md`) tested the waiver directly: it lifts
night orders per assigned customer by +14.9%, but night variable
contribution per assigned customer falls by Rs 12.48 over 8 weeks
(95% CI [-14.16, -10.80]) before any fixed store cost, and break-even
needs roughly a 67% lift. So end the universal waiver; any future
waiver should be a targeted test (basket threshold, reduced fee, or
near-break-even city) with variable contribution per assigned customer
declared as the primary outcome before launch.
Gurugram and Hyderabad lose ~Rs 50/order at half the density:
consolidate to fewer night stores or pause nights there until demand
density roughly doubles. Re-price the night fee rather than
discounting: average night delivery fee collected is Rs 11.58/order
(Rs 25 control, Rs 0 treatment; Rs 15 by day) against a hole of
Rs 21.52/order. The observed Rs 3.42 day-vs-night fee difference is
not the waiver's causal effect; that estimate comes from Module 4.

## Assumptions and limitations

- Store cost Rs 2,300/store-night is treated as fully incremental to
  nights and fixed per calendar night; if part is sunk (rent, base
  staff), true incremental loss is smaller.
- Rider cost is a flat per-order rate by hour; no distance, batching or
  idle-time modelling.
- 22% goods margin applied uniformly; no category mix, wastage or
  shrinkage.
- Contribution excludes overheads, marketing, payment fees and support
  costs - it is not net profit.
- Calendar assumes every night-enabled store operated every night from
  launch; no store opening/closing dates were supplied.
- Primary margin follows the cost sheet exactly and excludes refunds;
  sensitivity above shows refunds do not change the conclusion.
