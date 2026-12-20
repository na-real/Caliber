"""
Translates statistical experiment outputs into executive-ready business
recommendations, roll-out decisions, and annualized net revenue impact estimates.
"""

from __future__ import annotations
from typing import Any


def classify_and_recommend(experiments: list[dict[str, Any]]) -> list[dict[str, Any]]:
    recommendations: list[dict[str, Any]] = []

    for exp in experiments:
        conv = exp["conversion"]
        srm = exp["srm"]
        aov = exp["aov"]
        fin = exp["financials"]
        power = exp["power"]
        paradox = exp["simpsons_paradox"]
        cid = exp["campaign_id"]

        # Decision tree mirroring PayPal/industry experimentation review gates
        if srm["flagged"]:
            decision = "HOLD"
            badge_tone = "warning"
            headline = "Sample Ratio Mismatch detected — freeze rollout & audit randomization"
            rationale = (
                f"Observed traffic split is {srm['observed_treat_share']*100:.1f}% treatment vs. "
                f"{(1-srm['observed_treat_share'])*100:.1f}% control (chi-square p = {srm['p_value']:.2e}). "
                "Statistical inference is unreliable until assignment logging is fixed."
            )
            if paradox["detected"]:
                rationale += (
                    " Subgroup analysis also reveals Simpson's Paradox: the variant underperforms within "
                    "individual customer tiers despite appearing inflated by Power User mix skew."
                )
            action_items = [
                "Audit mobile push event-bucketing SDK for dropped control receipts.",
                "Re-run as a clean 50/50 stratified test across New, Occasional, and Power User tiers.",
                "Lower voucher cost from $5 to $2.50 or suppress pushes for Power Users to protect margin.",
            ]
            annual_impact = 0.0
            budget_delta_pct = -30

        elif conv["sig_fdr_05"] and conv["rel_lift_pct"] > 0 and fin["incremental_net_rev_usd"] > 0:
            decision = "SHIP"
            badge_tone = "positive"
            if aov["rel_lift_pct"] >= 8.0:
                headline = "Roll out Pay-in-4 reminder flow; strong AOV expansion drives revenue"
                rationale = (
                    f"Primary conversion lifted +{conv['rel_lift_pct']:.1f}% (FDR q = {conv['fdr_q_value']:.4f}) "
                    f"while AOV jumped +{aov['rel_lift_pct']:.1f}% (${aov['ctrl_usd']:.2f} to ${aov['treat_usd']:.2f}), "
                    f"generating ${fin['incremental_net_rev_usd']:,.0f} in incremental net revenue during the 28-day window."
                )
                action_items = [
                    "Ship to 100% of eligible abandoned carts above $60.",
                    "Set frequency cap at 1 reminder per 72 hours to prevent unsubscribe fatigue.",
                    "Shift +25% of lower-performing email budget into Pay Later lifecycle flows.",
                ]
                budget_delta_pct = 25
            else:
                headline = "Ship globally at 100%; clear statistically significant checkout lift"
                rationale = (
                    f"Treatment delivered +{conv['rel_lift_pct']:.1f}% relative lift "
                    f"(95% CI: [{conv['ci_rel_low_pct']:+.1f}%, {conv['ci_rel_high_pct']:+.1f}%], "
                    f"FDR q = {conv['fdr_q_value']:.4f}) with {power['achieved_power_pct']:.0f}% achieved power. "
                    f"30-day retention improved {exp['retention_30d']['delta_pp']:+.1f} pp."
                )
                action_items = [
                    "Ramp from 50% to 100% across North America, Europe, and APAC Mobile App first.",
                    "Monitor cashback liability weekly against the 3.8% take-rate guardrail.",
                    "Test a follow-up 2% vs. 3% cashback threshold to optimize promo ROI.",
                ]
                budget_delta_pct = 35
            # Annualize 28-day incremental lift (assuming scaling treatment to 100% traffic -> 2x test arm)
            annual_impact = round(fin["incremental_net_rev_usd"] * 2.0 * (365.0 / 28.0), -2)

        elif conv["sig_fdr_05"] and conv["rel_lift_pct"] < 0:
            decision = "KILL"
            badge_tone = "negative"
            headline = "Rollback immediately; onboarding friction reduces activation"
            rationale = (
                f"5-step rewards wizard reduced first-transaction conversion by {conv['rel_lift_pct']:.1f}% "
                f"(95% CI: [{conv['ci_rel_low_pct']:+.1f}%, {conv['ci_rel_high_pct']:+.1f}%], "
                f"FDR q = {conv['fdr_q_value']:.4f}) and eroded 30-day retention by "
                f"{exp['retention_30d']['delta_pp']:+.1f} pp."
            )
            action_items = [
                "Revert 100% of traffic to the 2-step express onboarding flow.",
                "Move rewards education to a dismissible post-activation tooltip.",
                "Reallocate saved engineering and promo budget to Checkout Cashback (CMP-01).",
            ]
            # Avoided annual loss from stopping rollout
            annual_impact = round(abs(fin["incremental_net_rev_usd"]) * 2.0 * (365.0 / 28.0), -2)
            budget_delta_pct = -60

        else:
            decision = "EXTEND"
            badge_tone = "neutral"
            headline = "Inconclusive & underpowered — collect more sample before deciding"
            rationale = (
                f"Observed +{conv['rel_lift_pct']:.1f}% lift is not statistically significant "
                f"(p = {conv['p_value']:.3f}, 95% CI spans zero: [{conv['ci_rel_low_pct']:+.1f}%, {conv['ci_rel_high_pct']:+.1f}%]). "
                f"Achieved power is only {power['achieved_power_pct']:.0f}% vs. the 80% target "
                f"(needs ~{power['required_n_per_arm']:,} users/arm)."
            )
            action_items = [
                "Extend runtime by 3-4 weeks to reach ~80% power for the +10% target MDE.",
                "Track referred merchant 90-day GMV before justifying the extra $5/side credit.",
                "Keep budget flat until confidence interval clears zero.",
            ]
            annual_impact = 0.0
            budget_delta_pct = 0

        exp["decision"] = decision
        exp["decision_tone"] = badge_tone

        recommendations.append({
            "campaign_id": cid,
            "short_name": exp["short_name"],
            "channel": exp["channel"],
            "decision": decision,
            "tone": badge_tone,
            "headline": headline,
            "rationale": rationale,
            "action_items": action_items,
            "suggested_budget_change_pct": budget_delta_pct,
            "projected_annual_impact_usd": annual_impact,
            "impact_label": "Avoided Annual Loss" if decision == "KILL" else "Projected Annual Lift",
        })

    return recommendations
