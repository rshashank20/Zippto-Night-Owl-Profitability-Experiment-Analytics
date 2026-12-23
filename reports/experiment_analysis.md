# Module 4 — Experiment analysis: does free night delivery pay?

## 1. Experiment design

- **Business hypothesis:** waiving the Rs 25 night delivery fee increases night ordering enough that the extra orders' variable margin covers the fee revenue given up.
- **Null / alternative (primary):** H0: mean night variable contribution per assigned customer is equal in both groups; H1: the means differ (two-sided, alpha = 0.05).
- **Treatment:** `free_delivery` — Rs 0 delivery fee on night (00:00-04:00 IST) orders since launch. **Control:** standard Rs 25 night fee. Day fees are Rs 15 in both groups.
- **Unit of randomisation and inference:** the customer. All standard errors are customer-level; orders from one customer are never treated as independent.
- **Intention-to-treat:** all 42,000 assigned customers (21,098 treatment, 20,902 control), including zero-order customers, analysed in their assigned group.
- **Observation period:** 8 post-launch weeks, 28 Sep-22 Nov 2026 (56 nights). Pre-launch balance window: 3 Aug-27 Sep 2026.
- **Selected primary outcome (one):** night variable contribution per assigned customer — net revenue (22% of (GMV - discount) + delivery fee) minus rider and packaging, excluding the shared fixed night-store cost the waiver does not cause. It was selected for this readout and was not documented in advance of the analysis, so no advance-declaration claim is made for it. Every other metric is an exploratory secondary; both unadjusted and Holm-adjusted p-values (and significance at 0.05 under each) are shown for that family.
- **Assumptions:** assignment is as recorded; no interference between customers except shared store/rider capacity (discussed in limitations); refunds attributed to the original order; primary margin follows the cost sheet exactly, refund adjustment is a labelled sensitivity.

## 2. Randomisation validation

- **Sample ratio mismatch:** 21,098 vs 20,902 against a 50/50 expectation: chi-square = 0.91, p = 0.339. No SRM signal.
- **Uniqueness/completeness:** 42,000 unique assigned customers, 0 missing city; assignment is 1:1 with the customer dimension (Module 1 check).
- **City balance:** chi-square p = 0.492; largest |SMD| across all balance checks = 0.031 (below the conventional 0.1 imbalance threshold).

| Balance covariate (pre-launch) | Treatment | Control | SMD | p |
|---|---|---|---|---|
| Orders per customer | 3.408 | 3.414 | -0.002 | 0.826 |
| GMV per customer (Rs) | 1961.779 | 1972.911 | -0.006 | 0.534 |
| Share with >=1 order | 0.868 | 0.858 | +0.031 | 0.002 |
| Tenure at launch (days) | 253.617 | 256.569 | -0.026 | 0.009 |
| Share in Bengaluru | 34.387% | 34.059% | +0.007 | 0.478 |
| Share in Gurugram | 17.675% | 18.171% | -0.013 | 0.185 |
| Share in Hyderabad | 17.665% | 17.850% | -0.005 | 0.620 |
| Share in Mumbai | 30.273% | 29.921% | +0.008 | 0.431 |

Balance is judged on SMD magnitude, not on p > 0.05 alone: with 42,000 customers even trivial gaps can be 'significant', and a non-significant p would not prove balance. All SMDs are small, so no covariate adjustment is needed for the headline readout.

- **Compliance (actual night fees):** treatment night orders at Rs 0: 100.0%; control night orders at Rs 25: 100.0%. Day orders at Rs 15: treatment 100.0%, control 100.0%. The waiver was applied as assigned; ITT and as-treated coincide.

## 3. Experiment scorecard (ITT, customer-level)

| Metric | Treatment | Control | Difference | Rel. lift | 95% CI | p (unadj.) | Holm p | Sig. unadj. | Sig. Holm |
|---|---|---|---|---|---|---|---|---|---|
| Night conversion rate | 21.53% | 21.18% | +0.35 pp | — | [-0.43, +1.14] pp | 0.377 | 0.826 | no | no |
| Night orders / assigned customer | 0.7467 | 0.6501 | +0.097 | +14.9% | [+0.07, +0.13] | <0.001 | <0.001 | yes | yes |
| Conditional freq. (orders/night buyer, descriptive) | 3.469 | 3.070 | +0.398 | +13.0% | [+0.33, +0.47] | <0.001 | <0.001 | yes | yes |
| Night AOV (Rs/order) | 475.54 | 474.54 | +0.993 | +0.2% | [-4.19, +6.22] | 0.708 | 0.826 | no | no |
| Night GMV / assigned (Rs) | 355.09 | 308.51 | +46.57 | +15.1% | [+32.03, +61.11] | <0.001 | <0.001 | yes | yes |
| Night contribution / order, accounting (Rs) | -32.91 | -8.31 | -24.60 | — (near-zero/negative base) | [-26.24, -23.00] | <0.001 | <0.001 | yes | yes |
| Night contribution / assigned, accounting (Rs) | -24.58 | -5.41 | -19.17 | — (near-zero/negative base) | [-20.50, -17.84] | <0.001 | <0.001 | yes | yes |
| **PRIMARY: night variable contribution / assigned (Rs)** | 27.82 | 40.30 | -12.48 | -31.0% | [-14.16, -10.80] | <0.001 | — (primary) | yes | — (primary) |
| Night fee revenue / assigned (Rs) | 0.00 | 16.25 | -16.25 | -100.0% | [-16.75, -15.76] | <0.001 | <0.001 | yes | yes |
| Day+night VARIABLE contribution / assigned (Rs, exploratory) | 364.37 | 371.84 | -7.465 | -2.0% | [-13.77, -1.16] | 0.020 | 0.102 | yes | no |
| Day+night contribution / assigned, accounting (Rs) | 311.97 | 326.13 | -14.16 | -4.3% | [-20.39, -7.93] | <0.001 | <0.001 | yes | yes |
| Day orders / assigned (cannibalisation check) | 3.4539 | 3.4213 | +0.033 | +1.0% | [-0.03, +0.09] | 0.275 | 0.826 | no | no |
| Day contribution / assigned (Rs) | 336.55 | 331.54 | +5.012 | +1.5% | [-1.07, +11.09] | 0.106 | 0.425 | no | no |

Methods: conversion = two-proportion z-test; per-assigned continuous outcomes = Welch's t-test on customer aggregates; AOV, margin per order and conditional frequency = customer-level bootstrap (5,000 reps, seed 42, resampling whole customers within group and recomputing the ratio). Relative lifts are shown where the control baseline is positive and material (including the primary outcome and combined day+night variable contribution) and suppressed only for negative/near-zero financial bases (night accounting contribution, whose control mean is negative), where a percentage would mislead; conversion is reported in percentage points. 'Sig. unadj.' uses the raw p-value; 'Sig. Holm' uses the Holm-adjusted p-value across the exploratory secondary family — a metric can be significant unadjusted but not after Holm correction, and only the adjusted column supports a family-wise claim. The primary outcome is not part of the Holm family.

**Reading:** the waiver does not measurably create new night buyers over 8 weeks — conversion +0.35 pp (p 0.377, CI includes zero) — the +0.0966 orders per assigned customer (+14.9%, p <0.001) come from buyers ordering more often (conditional frequency, descriptive). And the primary outcome moves the other way: variable contribution per assigned customer -12.48 Rs (95% CI [-14.16, -10.80], p <0.001). Demand responds; the waiver still loses money at variable level, before any fixed store cost. Adding daytime back in does not change that conclusion: combined day+night variable contribution per assigned customer (exploratory secondary, excluding allocated fixed store costs) is -7.47 Rs (95% CI [-13.77, -1.16], unadjusted p 0.020, Holm p 0.102). The daytime contribution estimate itself is positive but uncertain (see Section 5), so a partial daytime offset cannot be ruled out — but the combined variable point estimate remains negative (significant unadjusted, not after Holm correction).

![Treatment effects](figures/treatment_effects_ci.svg)

## 4. Novelty / persistence over 8 weeks

| Week | Conv. T | Conv. C | Orders/assigned T | C | Effect | Rel. lift | AOV T | AOV C | Var. contrib./assigned effect (Rs) [95% CI] |
|---|---|---|---|---|---|---|---|---|---|
| 1 (2026-09-28) | 8.57% | 6.61% | 0.1084 | 0.0794 | +0.0290 | +36.6% | 473 | 463 | -0.77 [-1.20, -0.33] |
| 2 (2026-10-05) | 8.14% | 6.75% | 0.1003 | 0.0789 | +0.0214 | +27.2% | 480 | 482 | -1.18 [-1.61, -0.74] |
| 3 (2026-10-12) | 7.67% | 7.09% | 0.0954 | 0.0851 | +0.0103 | +12.0% | 473 | 475 | -1.76 [-2.19, -1.33] |
| 4 (2026-10-19) | 7.48% | 6.75% | 0.0904 | 0.0790 | +0.0114 | +14.4% | 475 | 472 | -1.50 [-1.92, -1.08] |
| 5 (2026-10-26) | 7.31% | 6.78% | 0.0883 | 0.0801 | +0.0082 | +10.2% | 477 | 475 | -1.65 [-2.08, -1.22] |
| 6 (2026-11-02) | 7.54% | 6.89% | 0.0917 | 0.0815 | +0.0102 | +12.5% | 479 | 477 | -1.63 [-2.06, -1.20] |
| 7 (2026-11-09) | 7.19% | 6.77% | 0.0880 | 0.0819 | +0.0061 | +7.5% | 472 | 474 | -1.83 [-2.25, -1.41] |
| 8 (2026-11-16) | 6.92% | 7.17% | 0.0842 | 0.0843 | -0.0000 | -0.0% | 476 | 479 | -2.17 [-2.59, -1.74] |

Weeks 1-2 frequency effect +0.0505 orders/assigned vs weeks 7-8 +0.0061. Treatment-by-week interaction (customer-clustered SEs): frequency trend -0.0034/week (95% CI [-0.0043, -0.0025], p <0.001); variable-contribution trend -0.15 Rs/week (p <0.001).

**Verdict:** the treatment effect on night order frequency declines significantly over the 8 weeks (negative treatment-by-week interaction trend, customer-clustered SEs), judged on the interaction test — not on a visual decline or on week-by-week significance flips. By week 8 the estimated effect (-0.0000 orders/assigned, 95% CI [-0.0063, +0.0063]) is statistically indistinguishable from zero. That is consistent with novelty wearing off, but it does not prove the underlying novelty mechanism, nor that the effect has permanently disappeared — a longer window would be needed for either claim.

![Weekly novelty](figures/weekly_novelty.svg)

## 5. Economic impact: incremental vs accounting

Per 1,000 assigned customers over 8 weeks: **+97 incremental night orders**, +46,571 Rs incremental night GMV, fee revenue -16,253 Rs, variable contribution -12,477 Rs (refund-adjusted -12,734 Rs — conclusion unchanged).

- Fee forgone per incremental night order: Rs 168; net variable cost per incremental order after the extra orders' own margin: Rs 129. The extra demand does **not** compensate for the lost fee revenue.
- Variable margin per night order excluding delivery fee: Rs 37.13. Break-even requires incremental lift of about 67% (0.438 extra orders per assigned customer: fee lost on orders that would have happened anyway, divided by margin per extra order). Actual lift was 14.9% — roughly 4.5x short.
- **Accounting vs incremental:** the 896 store-nights cost Rs 2,060,800 in total (Rs 49.07 per assigned customer) whether or not the fee is waived — it is a shared fixed cost of running nights, not a cost caused by the waiver. Charging it to the experiment (accounting contribution per assigned) makes the waiver look worse by construction and answers a different question: whether night operations overall cover their fixed costs (Module 2: not yet, -Rs 21.52/order). Note the accounting gap is larger than the variable gap only because allocation spreads the same fixed total over orders, so the group ordering more bears a larger share — an artefact of allocation, not extra cash cost caused by the waiver. The experiment only identifies the waiver's incremental effect; it cannot establish whether launching nights itself was profitable, because there is no no-nights control arm.
- **Daytime cannibalisation:** day orders per assigned +0.0326 (p 0.275), day contribution per assigned +5.01 Rs (p 0.106); day+night accounting contribution per assigned -14.16 Rs, and combined day+night variable contribution per assigned -7.47 Rs (95% CI [-13.77, -1.16], unadjusted p 0.020, Holm p 0.102). The daytime point estimate is positive, so a partial daytime offset is possible, but it is statistically uncertain (its CI includes zero) and, on the combined variable estimate, not large enough to offset the night variable loss. This is not evidence of cannibalisation, and it is also not proof of zero daytime effect.

![Incremental economics](figures/incremental_economics.svg)

Exploratory city segments (customer city; not powered as separate experiments, Holm-unadjusted):

| City | Assigned | Orders/assigned T | C | Effect (p) | Var. contrib. effect Rs (p) |
|---|---|---|---|---|---|
| Bengaluru | 14,374 | 0.7359 | 0.6646 | +0.0713 (0.006) | -12.85 (<0.001) |
| Gurugram | 7,527 | 0.7654 | 0.6280 | +0.1374 (<0.001) | -10.43 (<0.001) |
| Hyderabad | 7,458 | 0.7124 | 0.6449 | +0.0675 (0.056) | -14.23 (<0.001) |
| Mumbai | 12,641 | 0.7681 | 0.6503 | +0.1178 (<0.001) | -12.26 (<0.001) |

## 6. Risks and limitations

- **Purchaser-only analyses are selection-biased:** conditional frequency compares different sets of people (treatment buyers include marginal customers the waiver attracted); it is labelled descriptive and carries no causal reading.
- **Repeated observations:** handled by customer-level aggregation, customer bootstrap and customer-clustered SEs; order-level tests would overstate precision.
- **Shared capacity / interference (SUTVA):** both groups draw on the same stores and riders, so treatment demand could degrade control service (or vice versa); the readout is the effect of waiving for half the base, and a universal waiver could behave differently at full load.
- **Multiple testing:** one selected primary outcome; secondaries are exploratory with Holm adjustment. City segments are hypothesis-generating only.
- **Horizon:** 8 weeks cannot measure long-term retention, habit formation after the waiver ends, or competitor response. A retention benefit large enough to offset the variable loss is possible in principle but is not evidenced here.
- **Statistical vs economic significance:** the demand lift is highly significant statistically and still economically insufficient; conversely the primary-outcome CI is the decision-relevant quantity, not its p-value alone.
- Cost-sheet assumptions (flat 22% goods margin, flat rider rates, Rs 2,300 fully incremental store-night cost) carry over from Module 2; the incremental waiver conclusion does not depend on the store-cost assumption because it is excluded from the primary outcome.

## 7. Recommendation

**Discontinue universal free night delivery; do not retain it in its current form.** It buys +14.9% more night orders at a variable loss of Rs 12.48 per assigned customer over 8 weeks (95% CI excludes zero), needs roughly 67% lift to break even against the Rs 25 fee. The daytime contribution estimate is positive but uncertain, and combined day+night variable contribution per assigned customer remains negative (-7.47 Rs, unadjusted p 0.020, Holm p 0.102), so a possible partial daytime offset does not rescue the waiver on current evidence (combined variable effect significant unadjusted, not after Holm correction). Statistical significance of the demand lift does not make it profitable.

**Test next instead (one change at a time, same ITT design):**
1. **Threshold waiver** — free delivery only above a basket threshold (e.g. Rs 699), targeting the AOV margin that actually pays for the fee; primary outcome unchanged.
2. **Reduced fee** — Rs 10-15 night fee instead of Rs 0, to find where demand response per rupee forgone is highest.
3. **City-targeted waiver** only where night density is near break-even (Bengaluru, Module 2), with city specified as a stratum in advance of that test rather than a post-hoc segment.

**Evidence needed before any long-term waiver:** a post-waiver retention readout (do treatment customers keep ordering at night once fees return?), capacity headroom at universal rollout, and a threshold/reduced-fee arm showing variable contribution per assigned customer at or above control. Until then, charge the fee.
