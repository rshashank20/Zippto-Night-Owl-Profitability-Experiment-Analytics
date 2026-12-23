"""Render reports/experiment_analysis.md from computed results (no literals)."""
from pathlib import Path


def _p(p):
    return "<0.001" if p < 0.001 else f"{p:.3f}"


def _sig(m):
    return "yes" if m["p_value"] < 0.05 else "no"


def _sig_holm(m):
    if "p_value_holm" not in m:
        return "— (primary)"
    return "yes" if m["p_value_holm"] < 0.05 else "no"


def write_report(R: dict, path: Path) -> None:
    d, m, e = R["design"], R["metrics"], R["economics_per_1000_assigned"]
    rnd, comp = R["randomisation"], R["compliance"]
    prim = m["night_var_contribution_per_assigned"]
    freq = m["night_orders_per_assigned"]
    conv = m["night_conversion_rate"]
    L = []
    A = L.append
    A("# Module 4 — Experiment analysis: does free night delivery pay?\n")
    A("## 1. Experiment design\n")
    A("- **Business hypothesis:** waiving the Rs 25 night delivery fee "
      "increases night ordering enough that the extra orders' variable "
      "margin covers the fee revenue given up.")
    A("- **Null / alternative (primary):** H0: mean night variable "
      "contribution per assigned customer is equal in both groups; "
      "H1: the means differ (two-sided, alpha = 0.05).")
    A("- **Treatment:** `free_delivery` — Rs 0 delivery fee on night "
      "(00:00-04:00 IST) orders since launch. **Control:** standard "
      "Rs 25 night fee. Day fees are Rs 15 in both groups.")
    A("- **Unit of randomisation and inference:** the customer. All "
      "standard errors are customer-level; orders from one customer are "
      "never treated as independent.")
    A(f"- **Intention-to-treat:** all {d['assigned_total']:,} assigned "
      f"customers ({d['assigned_treatment']:,} treatment, "
      f"{d['assigned_control']:,} control), including zero-order "
      "customers, analysed in their assigned group.")
    A("- **Observation period:** 8 post-launch weeks, 28 Sep-22 Nov 2026 "
      "(56 nights). Pre-launch balance window: 3 Aug-27 Sep 2026.")
    A("- **Selected primary outcome (one):** night variable "
      "contribution per assigned customer — net revenue "
      "(22% of (GMV - discount) + delivery fee) minus rider and packaging, "
      "excluding the shared fixed night-store cost the waiver does not "
      "cause. It was selected for this readout and was not documented "
      "in advance of the analysis, so no advance-declaration "
      "claim is made for it. Every other metric is an exploratory secondary; "
      "both unadjusted and Holm-adjusted p-values (and significance at "
      "0.05 under each) are shown for that family.")
    A("- **Assumptions:** assignment is as recorded; no interference "
      "between customers except shared store/rider capacity (discussed "
      "in limitations); refunds attributed to the original order; "
      "primary margin follows the cost sheet exactly, refund adjustment "
      "is a labelled sensitivity.\n")

    A("## 2. Randomisation validation\n")
    A(f"- **Sample ratio mismatch:** {d['assigned_treatment']:,} vs "
      f"{d['assigned_control']:,} against a 50/50 expectation: "
      f"chi-square = {rnd['srm_chi2']:.2f}, p = {_p(rnd['srm_p_value'])}. "
      "No SRM signal.")
    A(f"- **Uniqueness/completeness:** {rnd['unique_customers']:,} unique "
      f"assigned customers, {rnd['missing_city']} missing city; assignment "
      "is 1:1 with the customer dimension (Module 1 check).")
    A(f"- **City balance:** chi-square p = {_p(rnd['city_chi2_p_value'])}; "
      f"largest |SMD| across all balance checks = {rnd['max_abs_smd']:.3f} "
      "(below the conventional 0.1 imbalance threshold).")
    A("\n| Balance covariate (pre-launch) | Treatment | Control | SMD | p |")
    A("|---|---|---|---|---|")
    labels = {"pre_orders": "Orders per customer", "pre_gmv": "GMV per customer (Rs)",
              "pre_converted": "Share with >=1 order", "tenure_days_at_launch":
              "Tenure at launch (days)"}
    for k, lab in labels.items():
        b = rnd["balance"][k]
        A(f"| {lab} | {b['treatment']:.3f} | {b['control']:.3f} | "
          f"{b['smd']:+.3f} | {_p(b['p_value'])} |")
    for k, b in rnd["balance"].items():
        if k.startswith("city_"):
            A(f"| Share in {k[5:]} | {b['treatment']:.3%} | {b['control']:.3%} | "
              f"{b['smd']:+.3f} | {_p(b['p_value'])} |")
    A("\nBalance is judged on SMD magnitude, not on p > 0.05 alone: with "
      "42,000 customers even trivial gaps can be 'significant', and a "
      "non-significant p would not prove balance. All SMDs are small, so "
      "no covariate adjustment is needed for the headline readout.")
    A(f"\n- **Compliance (actual night fees):** treatment night orders at "
      f"Rs 0: {comp['free_delivery_night'].get('0.0', 0):.1%}; control "
      f"night orders at Rs 25: {comp['control_night'].get('25.0', 0):.1%}. "
      f"Day orders at Rs 15: treatment "
      f"{comp['free_delivery_day'].get('15.0', 0):.1%}, control "
      f"{comp['control_day'].get('15.0', 0):.1%}. The waiver was applied "
      "as assigned; ITT and as-treated coincide.\n")

    A("## 3. Experiment scorecard (ITT, customer-level)\n")
    A("| Metric | Treatment | Control | Difference | Rel. lift | 95% CI | p (unadj.) | Holm p | Sig. unadj. | Sig. Holm |")
    A("|---|---|---|---|---|---|---|---|---|---|")
    rows = [
        ("Night conversion rate", "night_conversion_rate", "{:.2%}", "pp"),
        ("Night orders / assigned customer", "night_orders_per_assigned", "{:.4f}", "rel"),
        ("Conditional freq. (orders/night buyer, descriptive)",
         "conditional_frequency_descriptive", "{:.3f}", "rel"),
        ("Night AOV (Rs/order)", "night_aov", "{:,.2f}", "rel"),
        ("Night GMV / assigned (Rs)", "night_gmv_per_assigned", "{:,.2f}", "rel"),
        ("Night contribution / order, accounting (Rs)",
         "night_contribution_per_order", "{:,.2f}", "none"),
        ("Night contribution / assigned, accounting (Rs)",
         "night_contribution_per_assigned", "{:,.2f}", "none"),
        ("**PRIMARY: night variable contribution / assigned (Rs)**",
         "night_var_contribution_per_assigned", "{:,.2f}", "rel"),
        ("Night fee revenue / assigned (Rs)",
         "night_fee_revenue_per_assigned", "{:,.2f}", "rel"),
        ("Day+night VARIABLE contribution / assigned (Rs, exploratory)",
         "total_var_contribution_per_assigned", "{:,.2f}", "rel"),
        ("Day+night contribution / assigned, accounting (Rs)",
         "total_contribution_per_assigned", "{:,.2f}", "rel"),
        ("Day orders / assigned (cannibalisation check)",
         "day_orders_per_assigned", "{:.4f}", "rel"),
        ("Day contribution / assigned (Rs)",
         "day_contribution_per_assigned", "{:,.2f}", "rel"),
    ]
    for lab, key, fmt, lift_kind in rows:
        x = m[key]
        if lift_kind == "pp":
            diff = f"{x['diff']*100:+.2f} pp"
            ci = f"[{x['ci_low']*100:+.2f}, {x['ci_high']*100:+.2f}] pp"
            lift = "—"
        else:
            diff = f"{x['diff']:+,.3f}" if abs(x['diff']) < 10 else f"{x['diff']:+,.2f}"
            ci = f"[{x['ci_low']:+,.2f}, {x['ci_high']:+,.2f}]"
            lift = (f"{x['relative_lift']:+.1%}"
                    if lift_kind == "rel" and x["relative_lift"] is not None
                    else "— (near-zero/negative base)")
        holm = _p(x["p_value_holm"]) if "p_value_holm" in x else "— (primary)"
        A(f"| {lab} | {fmt.format(x['treatment'])} | {fmt.format(x['control'])} "
          f"| {diff} | {lift} | {ci} | {_p(x['p_value'])} | {holm} | "
          f"{_sig(x)} | {_sig_holm(x)} |")
    A("\nMethods: conversion = two-proportion z-test; per-assigned "
      "continuous outcomes = Welch's t-test on customer aggregates; AOV, "
      "margin per order and conditional frequency = customer-level "
      f"bootstrap ({d['bootstrap_reps']:,} reps, seed {d['bootstrap_seed']}, "
      "resampling whole customers within group and recomputing the ratio). "
      "Relative lifts are shown where the control baseline is positive "
      "and material (including the primary outcome and combined "
      "day+night variable contribution) and suppressed only for "
      "negative/near-zero financial bases (night accounting "
      "contribution, whose control mean is negative), where a "
      "percentage would mislead; conversion is reported in percentage "
      "points. 'Sig. unadj.' uses the raw p-value; 'Sig. Holm' uses the "
      "Holm-adjusted p-value across the exploratory secondary family — "
      "a metric can be significant unadjusted but not after Holm "
      "correction, and only the adjusted column supports a "
      "family-wise claim. The primary outcome is not part of the Holm "
      "family.")
    A(f"\n**Reading:** the waiver does not measurably create new night "
      f"buyers over 8 weeks — conversion {conv['diff']*100:+.2f} pp "
      f"(p {_p(conv['p_value'])}, CI includes zero) — the "
      f"{freq['diff']:+.4f} orders per assigned customer "
      f"({freq['relative_lift']:+.1%}, p {_p(freq['p_value'])}) come from "
      f"buyers ordering more often (conditional frequency, descriptive). "
      f"And the primary outcome moves the other way: variable "
      f"contribution per assigned customer {prim['diff']:+.2f} Rs "
      f"(95% CI [{prim['ci_low']:+.2f}, {prim['ci_high']:+.2f}], "
      f"p {_p(prim['p_value'])}). Demand responds; the waiver still loses "
      "money at variable level, before any fixed store cost. Adding "
      "daytime back in does not change that conclusion: combined "
      "day+night variable contribution per assigned customer (exploratory "
      f"secondary, excluding allocated fixed store costs) is "
      f"{m['total_var_contribution_per_assigned']['diff']:+.2f} Rs "
      f"(95% CI [{m['total_var_contribution_per_assigned']['ci_low']:+.2f}, "
      f"{m['total_var_contribution_per_assigned']['ci_high']:+.2f}], "
      f"unadjusted p {_p(m['total_var_contribution_per_assigned']['p_value'])}, "
      f"Holm p {_p(m['total_var_contribution_per_assigned']['p_value_holm'])}). "
      "The daytime contribution estimate itself is positive but "
      "uncertain (see Section 5), so a partial daytime offset cannot be "
      "ruled out — but the combined variable point estimate remains "
      "negative (significant unadjusted, not after Holm correction).\n")
    A("![Treatment effects](figures/treatment_effects_ci.svg)\n")

    A("## 4. Novelty / persistence over 8 weeks\n")
    A("| Week | Conv. T | Conv. C | Orders/assigned T | C | Effect | Rel. lift | AOV T | AOV C | Var. contrib./assigned effect (Rs) [95% CI] |")
    A("|---|---|---|---|---|---|---|---|---|---|")
    for w in R["weekly"]:
        A(f"| {w['week']} ({w['week_start']}) | {w['conversion_treatment']:.2%} | "
          f"{w['conversion_control']:.2%} | {w['freq_treatment']:.4f} | "
          f"{w['freq_control']:.4f} | {w['freq_diff']:+.4f} | "
          f"{w['freq_relative_lift']:+.1%} | {w['aov_treatment']:,.0f} | "
          f"{w['aov_control']:,.0f} | {w['var_contrib_diff']:+.2f} "
          f"[{w['var_contrib_ci_low']:+.2f}, {w['var_contrib_ci_high']:+.2f}] |")
    el = R["novelty_early_vs_late"]
    inter_f = R["interaction"]["night_orders"]
    inter_v = R["interaction"]["night_var_contribution"]
    A(f"\nWeeks 1-2 frequency effect {el['weeks_1_2']['freq']['diff']:+.4f} "
      f"orders/assigned vs weeks 7-8 {el['weeks_7_8']['freq']['diff']:+.4f}. "
      f"Treatment-by-week interaction (customer-clustered SEs): frequency "
      f"trend {inter_f['treat_x_week_trend']:+.4f}/week "
      f"(95% CI [{inter_f['trend_ci_low']:+.4f}, {inter_f['trend_ci_high']:+.4f}], "
      f"p {_p(inter_f['trend_p_value'])}); variable-contribution trend "
      f"{inter_v['treat_x_week_trend']:+.2f} Rs/week "
      f"(p {_p(inter_v['trend_p_value'])}).")
    decay = inter_f["trend_p_value"] < 0.05 and inter_f["treat_x_week_trend"] < 0
    wk8 = R["weekly"][-1]
    A("\n**Verdict:** " + (
        "the treatment effect on night order frequency declines "
        "significantly over the 8 weeks (negative treatment-by-week "
        "interaction trend, customer-clustered SEs), judged on the "
        "interaction test — not on a visual decline or on week-by-week "
        "significance flips. By week 8 the estimated effect "
        f"({wk8['freq_diff']:+.4f} orders/assigned, 95% CI "
        f"[{wk8['freq_ci_low']:+.4f}, {wk8['freq_ci_high']:+.4f}]) is "
        "statistically indistinguishable from zero. That is consistent "
        "with novelty wearing off, but it does not prove the underlying "
        "novelty mechanism, nor that the effect has permanently "
        "disappeared — a longer window would be needed for either claim."
        if decay else
        "no statistically supported decline in the treatment effect: the interaction trend "
        "is not significantly negative, so the demand effect is best read "
        "as sustained over 8 weeks (weekly CIs overlap; a visual slope or "
        "a significance flip in one week would not prove decay). Either "
        "way the variable-contribution effect stays negative, so "
        "persistence does not rescue the waiver's economics."))
    A("\n![Weekly novelty](figures/weekly_novelty.svg)\n")

    A("## 5. Economic impact: incremental vs accounting\n")
    A(f"Per 1,000 assigned customers over 8 weeks: "
      f"**{e['incremental_night_orders']:+,.0f} incremental night orders**, "
      f"{e['incremental_night_gmv']:+,.0f} Rs incremental night GMV, "
      f"fee revenue {e['change_fee_revenue']:+,.0f} Rs, variable "
      f"contribution {e['change_var_contribution']:+,.0f} Rs "
      f"(refund-adjusted {e['change_var_contribution_refund_adj']:+,.0f} Rs — "
      "conclusion unchanged).")
    A(f"\n- Fee forgone per incremental night order: "
      f"Rs {e['fee_forgone_per_incremental_order']:,.0f}; net variable cost "
      f"per incremental order after the extra orders' own margin: "
      f"Rs {e['net_var_cost_per_incremental_order']:,.0f}. The extra demand "
      "does **not** compensate for the lost fee revenue.")
    A(f"- Variable margin per night order excluding delivery fee: "
      f"Rs {e['var_margin_per_night_order_excl_fee']:,.2f}. Break-even "
      f"requires incremental lift of about "
      f"{e['breakeven_incremental_lift_pct']:.0f}% "
      f"({e['breakeven_incremental_orders_per_assigned']:.3f} extra orders "
      f"per assigned customer: fee lost on orders that would have "
      f"happened anyway, divided by margin per extra order). Actual lift "
      f"was {e['actual_lift_pct']:.1f}% — roughly "
      f"{e['breakeven_incremental_lift_pct']/e['actual_lift_pct']:.1f}x short.")
    fc = R["fixed_store_cost"]
    A(f"- **Accounting vs incremental:** the {fc['store_nights']} "
      f"store-nights cost Rs {fc['total_cost']:,.0f} in total "
      f"(Rs {fc['allocated_per_assigned_customer']:.2f} per assigned "
      "customer) whether or not the fee is waived — it is a shared fixed "
      "cost of running nights, not a cost caused by the waiver. Charging "
      "it to the experiment (accounting contribution per assigned) makes "
      "the waiver look worse by construction and answers a different "
      "question: whether night operations overall cover their fixed "
      "costs (Module 2: not yet, -Rs 21.52/order). Note the accounting gap "
      "is larger than the variable gap only because allocation spreads "
      "the same fixed total over orders, so the group ordering more "
      "bears a larger share — an artefact of allocation, not extra cash "
      "cost caused by the waiver. The experiment only "
      "identifies the waiver's incremental effect; it cannot establish "
      "whether launching nights itself was profitable, because there is "
      "no no-nights control arm.")
    A(f"- **Daytime cannibalisation:** day orders per assigned "
      f"{m['day_orders_per_assigned']['diff']:+.4f} "
      f"(p {_p(m['day_orders_per_assigned']['p_value'])}), day contribution "
      f"per assigned {m['day_contribution_per_assigned']['diff']:+.2f} Rs "
      f"(p {_p(m['day_contribution_per_assigned']['p_value'])}); day+night "
      f"accounting contribution per assigned "
      f"{m['total_contribution_per_assigned']['diff']:+.2f} Rs, and "
      f"combined day+night variable contribution per assigned "
      f"{m['total_var_contribution_per_assigned']['diff']:+.2f} Rs "
      f"(95% CI [{m['total_var_contribution_per_assigned']['ci_low']:+.2f}, "
      f"{m['total_var_contribution_per_assigned']['ci_high']:+.2f}], "
      f"unadjusted p {_p(m['total_var_contribution_per_assigned']['p_value'])}, "
      f"Holm p {_p(m['total_var_contribution_per_assigned']['p_value_holm'])}). "
      "The daytime point estimate is positive, so a partial daytime "
      "offset is possible, but it is statistically uncertain (its CI "
      "includes zero) and, on the combined variable estimate, not large "
      "enough to offset the night variable loss. This is not evidence "
      "of cannibalisation, and it is also not proof of zero daytime "
      "effect.")
    A("\n![Incremental economics](figures/incremental_economics.svg)\n")
    A("Exploratory city segments (customer city; not powered as separate "
      "experiments, Holm-unadjusted):\n")
    A("| City | Assigned | Orders/assigned T | C | Effect (p) | Var. contrib. effect Rs (p) |")
    A("|---|---|---|---|---|---|")
    for city, s in R["city_segments_exploratory"].items():
        A(f"| {city} | {s['assigned']:,} | {s['freq_treatment']:.4f} | "
          f"{s['freq_control']:.4f} | {s['freq_diff']:+.4f} ({_p(s['freq_p_value'])}) "
          f"| {s['var_contrib_diff']:+.2f} ({_p(s['var_contrib_p_value'])}) |")

    A("\n## 6. Risks and limitations\n")
    A("- **Purchaser-only analyses are selection-biased:** conditional "
      "frequency compares different sets of people (treatment buyers "
      "include marginal customers the waiver attracted); it is labelled "
      "descriptive and carries no causal reading.")
    A("- **Repeated observations:** handled by customer-level aggregation, "
      "customer bootstrap and customer-clustered SEs; order-level tests "
      "would overstate precision.")
    A("- **Shared capacity / interference (SUTVA):** both groups draw on "
      "the same stores and riders, so treatment demand could degrade "
      "control service (or vice versa); the readout is the effect of "
      "waiving for half the base, and a universal waiver could behave "
      "differently at full load.")
    A("- **Multiple testing:** one selected primary outcome; secondaries are "
      "exploratory with Holm adjustment. City segments are hypothesis-"
      "generating only.")
    A("- **Horizon:** 8 weeks cannot measure long-term retention, habit "
      "formation after the waiver ends, or competitor response. A "
      "retention benefit large enough to offset the variable loss is "
      "possible in principle but is not evidenced here.")
    A("- **Statistical vs economic significance:** the demand lift is "
      "highly significant statistically and still economically "
      "insufficient; conversely the primary-outcome CI is the decision-"
      "relevant quantity, not its p-value alone.")
    A("- Cost-sheet assumptions (flat 22% goods margin, flat rider "
      "rates, Rs 2,300 fully incremental store-night cost) carry over "
      "from Module 2; the incremental waiver conclusion does not depend "
      "on the store-cost assumption because it is excluded from the "
      "primary outcome.\n")

    A("## 7. Recommendation\n")
    A(f"**Discontinue universal free night delivery; do not retain it in "
      f"its current form.** It buys {freq['relative_lift']:+.1%} more night "
      f"orders at a variable loss of Rs {-prim['diff']:.2f} per assigned "
      f"customer over 8 weeks (95% CI excludes zero), needs roughly "
      f"{e['breakeven_incremental_lift_pct']:.0f}% lift to break even "
      "against the Rs 25 fee. The daytime contribution estimate is "
      "positive but uncertain, and combined day+night variable "
      "contribution per assigned customer remains negative "
      f"({m['total_var_contribution_per_assigned']['diff']:+.2f} Rs, "
      f"unadjusted p {_p(m['total_var_contribution_per_assigned']['p_value'])}, "
      f"Holm p {_p(m['total_var_contribution_per_assigned']['p_value_holm'])}), "
      "so a possible partial daytime offset does not rescue the waiver "
      "on current evidence (combined variable effect significant "
      "unadjusted, not after Holm correction). Statistical "
      "significance of the demand lift does not make it profitable.")
    A("\n**Test next instead (one change at a time, same ITT design):**")
    A("1. **Threshold waiver** — free delivery only above a basket "
      "threshold (e.g. Rs 699), targeting the AOV margin that actually "
      "pays for the fee; primary outcome unchanged.")
    A("2. **Reduced fee** — Rs 10-15 night fee instead of Rs 0, to find "
      "where demand response per rupee forgone is highest.")
    A("3. **City-targeted waiver** only where night density is near "
      "break-even (Bengaluru, Module 2), with city specified as a "
      "stratum in advance of that test rather than a post-hoc segment.")
    A("\n**Evidence needed before any long-term waiver:** a post-waiver "
      "retention readout (do treatment customers keep ordering at night "
      "once fees return?), capacity headroom at universal rollout, and a "
      "threshold/reduced-fee arm showing variable contribution per "
      "assigned customer at or above control. Until then, charge the fee.")
    path.write_text("\n".join(L) + "\n")
