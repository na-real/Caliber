"""
Deterministic benchmark dataset generator for the PayPulse / Caliber
Marketing, Payments & A/B Testing Workbench.

Produces realistic customer, campaign, assignment, conversion event, and
payment transaction tables modeling five distinct real-world experimentation
outcomes:
  - CMP-01: Clear statistical winner (Ship)
  - CMP-02: Modest CVR lift + strong AOV uplift (Ship with guardrail)
  - CMP-03: Sample Ratio Mismatch (SRM) + Simpson's Paradox (Hold / Debug)
  - CMP-04: Underpowered / inconclusive lift (Extend / Iterate)
  - CMP-05: Negative friction regression (Rollback)
"""

from __future__ import annotations

import pathlib
import numpy as np
import pandas as pd

SEED = 20260417
ROOT = pathlib.Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"

REGIONS = ["North America", "Europe", "APAC", "LATAM"]
REGION_WEIGHTS = [0.40, 0.28, 0.20, 0.12]

DEVICES = ["Mobile App", "Mobile Web", "Desktop"]
DEVICE_WEIGHTS = [0.46, 0.24, 0.30]

TIERS = ["New", "Occasional", "Power User"]
TIER_WEIGHTS = [0.32, 0.43, 0.25]

ACQ_SOURCES = ["Organic", "Paid Search", "Email", "Social", "Partner"]
ACQ_WEIGHTS = [0.31, 0.26, 0.16, 0.15, 0.12]


def build_campaigns() -> pd.DataFrame:
    return pd.DataFrame([
        {
            "campaign_id": "CMP-01",
            "name": "Checkout Cashback Banner",
            "short_name": "Checkout Cashback",
            "channel": "Checkout",
            "objective": "Increase first-time checkout completion rate with targeted 3% cashback framing.",
            "hypothesis": "Surfacing a clear 3% cashback banner on carts >= $50 lifts completed checkout rate by at least +8% relative without eroding net contribution margin.",
            "primary_metric": "Checkout Conversion Rate",
            "guardrail_metric": "30-Day Retention & Net Margin",
            "start_date": "2026-02-01",
            "end_date": "2026-02-28",
            "budget_usd": 42000.0,
            "target_mde_rel": 0.08,
            "alpha": 0.05,
            "expected_split": 0.50,
            "control_label": "Standard Checkout CTA",
            "variant_label": "3% Cashback Banner ($50+)",
        },
        {
            "campaign_id": "CMP-02",
            "name": "Pay Later Reminder Email",
            "short_name": "Pay Later Email",
            "channel": "Email",
            "objective": "Drive higher-ticket checkout recovery via installment reminder emails.",
            "hypothesis": "Sending a 4-installment breakdown reminder 6h after cart abandonment lifts conversion by >= +5% and increases AOV by >= +8%.",
            "primary_metric": "Email-to-Order CVR",
            "guardrail_metric": "Average Order Value (AOV)",
            "start_date": "2026-02-01",
            "end_date": "2026-02-28",
            "budget_usd": 24000.0,
            "target_mde_rel": 0.05,
            "alpha": 0.05,
            "expected_split": 0.50,
            "control_label": "Single Cart Reminder",
            "variant_label": "Pay-in-4 Cost Breakdown",
        },
        {
            "campaign_id": "CMP-03",
            "name": "Mobile Push Re-engagement",
            "short_name": "Push Re-engage",
            "channel": "Mobile Push",
            "objective": "Reactivate dormant wallet users with time-optimized push notifications and a $5 voucher.",
            "hypothesis": "Sending localized evening push nudges with a $5 credit lifts reactivation CVR by >= +7% relative.",
            "primary_metric": "Reactivation CVR",
            "guardrail_metric": "Sample Ratio Balance & Margin",
            "start_date": "2026-02-01",
            "end_date": "2026-02-28",
            "budget_usd": 31000.0,
            "target_mde_rel": 0.07,
            "alpha": 0.05,
            "expected_split": 0.50,
            "control_label": "Standard Push Cadence",
            "variant_label": "Smart Evening Push + $5",
        },
        {
            "campaign_id": "CMP-04",
            "name": "Merchant Referral Double-Sided",
            "short_name": "Merchant Referral",
            "channel": "Referral",
            "objective": "Test whether increasing both sides of the referral reward accelerates merchant signups.",
            "hypothesis": "Raising referral rewards from $10 single-sided to $15 double-sided increases qualified referral conversion by >= +10%.",
            "primary_metric": "Qualified Referral CVR",
            "guardrail_metric": "CAC Payback & Fraud Rate",
            "start_date": "2026-02-01",
            "end_date": "2026-02-28",
            "budget_usd": 19000.0,
            "target_mde_rel": 0.10,
            "alpha": 0.05,
            "expected_split": 0.50,
            "control_label": "$10 Referrer Credit",
            "variant_label": "$15 / $15 Double-Sided",
        },
        {
            "campaign_id": "CMP-05",
            "name": "Rewards Tier Onboarding Wizard",
            "short_name": "Rewards Onboarding",
            "channel": "Onboarding",
            "objective": "Educate new users on tiered rewards immediately during account onboarding.",
            "hypothesis": "A 5-step interactive rewards walkthrough lifts first-transaction conversion by >= +6% relative.",
            "primary_metric": "First-Txn Activation CVR",
            "guardrail_metric": "Onboarding Drop-off Rate",
            "start_date": "2026-02-01",
            "end_date": "2026-02-28",
            "budget_usd": 16500.0,
            "target_mde_rel": 0.06,
            "alpha": 0.05,
            "expected_split": 0.50,
            "control_label": "2-Step Express Flow",
            "variant_label": "5-Step Rewards Wizard",
        },
    ])


def generate_customers(rng: np.random.Generator, n_customers: int = 42000) -> pd.DataFrame:
    ids = np.arange(100001, 100001 + n_customers)
    # 6 monthly signup cohorts from 2025-09 to 2026-02
    start = pd.Timestamp("2025-09-01")
    day_offsets = rng.integers(0, 175, size=n_customers)
    signup_dates = [start + pd.Timedelta(days=int(d)) for d in day_offsets]
    signup_str = [d.strftime("%Y-%m-%d") for d in signup_dates]
    cohort_str = [d.strftime("%Y-%m") for d in signup_dates]

    return pd.DataFrame({
        "customer_id": ids,
        "signup_date": signup_str,
        "signup_cohort": cohort_str,
        "region": rng.choice(REGIONS, size=n_customers, p=REGION_WEIGHTS),
        "device_type": rng.choice(DEVICES, size=n_customers, p=DEVICE_WEIGHTS),
        "customer_tier": rng.choice(TIERS, size=n_customers, p=TIER_WEIGHTS),
        "acquisition_src": rng.choice(ACQ_SOURCES, size=n_customers, p=ACQ_WEIGHTS),
    })


def generate_experiments(
    rng: np.random.Generator,
    customers: pd.DataFrame,
    campaigns: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Assign subsets of customers to each campaign and simulate daily funnel events.
    """
    # Per-campaign experiment configuration
    specs = {
        "CMP-01": {
            "n_users": 24000,
            "treat_prob": 0.500,
            "exposure_rate": 0.96,
            "view_rate": 0.94,
            "base_ctr": 0.285,
            "treat_ctr_mult": 1.15,
            "base_cvr_given_click": 0.340,
            "treat_cvr_mult": 1.02,   # Combined ~+17% rel CVR lift -> strong winner
            "base_aov": 86.0,
            "treat_aov_mult": 1.03,
            "take_rate": 0.038,       # Platform fee + interchange contribution margin (~3.8% GMV)
            "fixed_margin_per_txn": 11.2,
            "discount_per_conv_ctrl": 0.0,
            "discount_per_conv_treat": 2.45,
            "base_ret30": 0.54,
            "treat_ret30_delta": 0.03,
        },
        "CMP-02": {
            "n_users": 20000,
            "treat_prob": 0.500,
            "exposure_rate": 0.93,
            "view_rate": 0.86,
            "base_ctr": 0.220,
            "treat_ctr_mult": 1.06,
            "base_cvr_given_click": 0.300,
            "treat_cvr_mult": 1.02,
            "base_aov": 118.0,
            "treat_aov_mult": 1.13,   # Strong AOV lift!
            "take_rate": 0.042,
            "fixed_margin_per_txn": 13.5,
            "discount_per_conv_ctrl": 0.0,
            "discount_per_conv_treat": 0.80,
            "base_ret30": 0.51,
            "treat_ret30_delta": 0.02,
        },
        "CMP-03": {
            # Intentional Sample Ratio Mismatch: 52.3% treatment vs 47.7% control
            "n_users": 18000,
            "treat_prob": 0.523,
            "exposure_rate": 0.91,
            "view_rate": 0.88,
            "base_ctr": 0.205,
            "treat_ctr_mult": 1.01,
            "base_cvr_given_click": 0.285,
            "treat_cvr_mult": 1.00,
            "base_aov": 64.0,
            "treat_aov_mult": 0.98,
            "take_rate": 0.035,
            "fixed_margin_per_txn": 9.8,
            "discount_per_conv_ctrl": 0.0,
            "discount_per_conv_treat": 5.00,
            "base_ret30": 0.44,
            "treat_ret30_delta": -0.015,
        },
        "CMP-04": {
            # Smaller sample size -> intentionally underpowered / inconclusive
            "n_users": 5600,
            "treat_prob": 0.500,
            "exposure_rate": 0.92,
            "view_rate": 0.90,
            "base_ctr": 0.215,
            "treat_ctr_mult": 1.045,
            "base_cvr_given_click": 0.265,
            "treat_cvr_mult": 1.01,
            "base_aov": 142.0,
            "treat_aov_mult": 1.01,
            "take_rate": 0.044,
            "fixed_margin_per_txn": 19.5,
            "discount_per_conv_ctrl": 10.00,
            "discount_per_conv_treat": 15.00,
            "base_ret30": 0.58,
            "treat_ret30_delta": 0.01,
        },
        "CMP-05": {
            # Friction regression: 5-step onboarding hurts completion
            "n_users": 15000,
            "treat_prob": 0.500,
            "exposure_rate": 0.97,
            "view_rate": 0.95,
            "base_ctr": 0.340,
            "treat_ctr_mult": 0.91,
            "base_cvr_given_click": 0.380,
            "treat_cvr_mult": 0.94,
            "base_aov": 72.0,
            "treat_aov_mult": 1.01,
            "take_rate": 0.036,
            "fixed_margin_per_txn": 10.5,
            "discount_per_conv_ctrl": 0.0,
            "discount_per_conv_treat": 1.10,
            "base_ret30": 0.49,
            "treat_ret30_delta": -0.025,
        },
    }

    region_mult = {"North America": 1.12, "Europe": 1.00, "APAC": 0.92, "LATAM": 0.85}
    device_mult = {"Mobile App": 1.14, "Mobile Web": 0.86, "Desktop": 1.05}
    tier_mult = {"New": 0.90, "Occasional": 1.00, "Power User": 1.18}

    exp_start = pd.Timestamp("2026-02-01")
    all_assignments = []
    all_events = []
    assignment_id = 1
    event_id = 1

    cust_ids = customers["customer_id"].to_numpy()
    cust_region = customers["region"].to_numpy()
    cust_device = customers["device_type"].to_numpy()
    cust_tier = customers["customer_tier"].to_numpy()

    for _, cmp_row in campaigns.iterrows():
        cid = cmp_row["campaign_id"]
        sp = specs[cid]
        n = sp["n_users"]
        chosen_idx = rng.choice(len(customers), size=n, replace=False)

        day_offsets = rng.integers(0, 28, size=n)
        assigned_dates = [(exp_start + pd.Timedelta(days=int(d))).strftime("%Y-%m-%d") for d in day_offsets]

        regions = cust_region[chosen_idx]
        devices = cust_device[chosen_idx]
        tiers = cust_tier[chosen_idx]
        c_ids = cust_ids[chosen_idx]

        # Variant assignment
        if cid == "CMP-03":
            # Induce mild mix skew toward Mobile App / Power Users in treatment
            # so aggregate looks slightly different from subgroup effects (Simpson's Paradox)
            base_p = np.full(n, sp["treat_prob"])
            base_p += np.where(tiers == "Power User", 0.24, 0.0)
            base_p -= np.where(tiers == "New", 0.22, 0.0)
            base_p = np.clip(base_p, 0.20, 0.82)
            is_treat = rng.random(n) < base_p
        else:
            is_treat = rng.random(n) < sp["treat_prob"]

        variants = np.where(is_treat, "treatment", "control")
        exposed = (rng.random(n) < sp["exposure_rate"]).astype(int)

        # Region / Device / Tier baseline multipliers
        rm = np.array([region_mult[r] for r in regions])
        dm = np.array([device_mult[d] for d in devices])
        tm = np.array([tier_mult[t] for t in tiers])

        # Slight heterogeneous treatment effects for richer segment heatmap
        het_mult = np.ones(n)
        if cid == "CMP-01":
            het_mult = np.where(devices == "Mobile App", 1.07, np.where(regions == "LATAM", 0.96, 1.0))
        elif cid == "CMP-02":
            het_mult = np.where(devices == "Desktop", 1.06, 1.0)
        elif cid == "CMP-03":
            # Simpson's Paradox! Stronger baseline gap for Power Users vs New inside CMP-03
            # makes aggregate lift appear positive while every tier is actually negative.
            tm = np.where(tiers == "Power User", 1.58, np.where(tiers == "New", 0.62, 1.0))
            het_mult = np.where(is_treat, 0.91, 1.0)
        elif cid == "CMP-05":
            het_mult = np.where(tiers == "New", 0.94, 1.0)

        p_view = np.clip(sp["view_rate"] * exposed, 0.0, 1.0)
        viewed = (rng.random(n) < p_view).astype(int)

        ctr = sp["base_ctr"] * rm * dm * tm * np.where(is_treat, sp["treat_ctr_mult"], 1.0)
        if cid == "CMP-03":
            ctr = ctr * het_mult
        ctr = np.clip(ctr, 0.01, 0.85)
        clicked = ((viewed == 1) & (rng.random(n) < ctr)).astype(int)

        cvr_c = sp["base_cvr_given_click"] * np.where(is_treat, sp["treat_cvr_mult"], 1.0)
        if cid != "CMP-03":
            cvr_c = cvr_c * np.where(is_treat, het_mult, 1.0)
        cvr_c = np.clip(cvr_c, 0.02, 0.90)
        converted = ((clicked == 1) & (rng.random(n) < cvr_c)).astype(int)

        # Retention conditional on conversion
        ret_p = np.clip(sp["base_ret30"] + np.where(is_treat, sp["treat_ret30_delta"], 0.0), 0.1, 0.95)
        retained = ((converted == 1) & (rng.random(n) < ret_p)).astype(int)

        # Order value (lognormal around AOV) for converted users
        aov_mean = sp["base_aov"] * np.where(is_treat, sp["treat_aov_mult"], 1.0)
        # Slightly higher AOV for Power Users
        aov_mean = aov_mean * np.where(tiers == "Power User", 1.24, np.where(tiers == "New", 0.82, 1.0))
        log_sigma = 0.42
        mu = np.log(aov_mean) - 0.5 * log_sigma**2
        order_val = np.where(converted == 1, np.round(rng.lognormal(mu, log_sigma), 2), 0.0)

        discount_val = np.where(
            converted == 1,
            np.where(is_treat, sp["discount_per_conv_treat"], sp["discount_per_conv_ctrl"]),
            0.0,
        )
        # Net revenue = transaction fee + fixed LTV contribution - promo discount
        net_rev = np.where(
            converted == 1,
            np.round(order_val * sp["take_rate"] + sp["fixed_margin_per_txn"] - discount_val, 2),
            0.0,
        )

        # Build dataframes for this campaign
        a_ids = np.arange(assignment_id, assignment_id + n)
        assignment_id += n
        e_ids = np.arange(event_id, event_id + n)
        event_id += n

        all_assignments.append(pd.DataFrame({
            "assignment_id": a_ids,
            "campaign_id": cid,
            "customer_id": c_ids,
            "variant": variants,
            "assigned_date": assigned_dates,
            "channel_touch": cmp_row["channel"],
            "exposed": exposed,
        }))

        all_events.append(pd.DataFrame({
            "event_id": e_ids,
            "assignment_id": a_ids,
            "campaign_id": cid,
            "customer_id": c_ids,
            "event_date": assigned_dates,
            "viewed": viewed,
            "clicked": clicked,
            "converted": converted,
            "retained_30d": retained,
            "order_value_usd": order_val,
            "discount_usd": np.round(discount_val, 2),
            "net_revenue_usd": net_rev,
        }))

    return pd.concat(all_assignments, ignore_index=True), pd.concat(all_events, ignore_index=True)


PAYMENT_METHODS = ["PayPal Wallet", "Card", "Bank Transfer", "Pay Later"]
METHOD_FEES = {
    "PayPal Wallet": (0.0249, 0.30),
    "Card": (0.0289, 0.30),
    "Bank Transfer": (0.0120, 0.25),
    "Pay Later": (0.0320, 0.35),
}
FAILURE_REASONS_BY_METHOD = {
    "Card": (
        ["Issuer Declined", "Insufficient Funds", "Card Expired", "3DS Auth Failed", "Risk Hold", "Network Timeout"],
        [0.34, 0.24, 0.14, 0.14, 0.08, 0.06],
    ),
    "PayPal Wallet": (
        ["Insufficient Funds", "Risk Hold", "Network Timeout", "Issuer Declined"],
        [0.42, 0.28, 0.18, 0.12],
    ),
    "Bank Transfer": (
        ["Insufficient Funds", "Network Timeout", "Risk Hold"],
        [0.54, 0.30, 0.16],
    ),
    "Pay Later": (
        ["Risk Hold", "Issuer Declined", "Network Timeout", "Insufficient Funds"],
        [0.46, 0.24, 0.16, 0.14],
    ),
}


def generate_payment_transactions(
    rng: np.random.Generator,
    assignments: pd.DataFrame,
    events: pd.DataFrame,
) -> pd.DataFrame:
    """
    Generate payment-level transactions for converted orders (succeeded/refunded)
    plus realistic failed/declined checkout attempts and retry recoveries.
    Uses its own RNG stream so upstream A/B test draws remain unchanged.
    """
    merged = events.merge(
        assignments[["assignment_id", "variant"]],
        on="assignment_id",
        how="left",
    )

    conv_df = merged[merged["converted"] == 1].copy()
    # Non-converted clicks produce a subset of failed/declined payment attempts
    click_fail_pool = merged[(merged["clicked"] == 1) & (merged["converted"] == 0)]
    fail_sample = click_fail_pool.sample(frac=0.26, random_state=SEED + 101).copy()

    rows: list[dict] = []
    txn_id = 500001

    def pick_method(cid: str, variant: str) -> str:
        if cid == "CMP-02" and variant == "treatment":
            probs = [0.30, 0.24, 0.10, 0.36]  # Pay Later Email drives Pay Later adoption
        elif cid == "CMP-01":
            probs = [0.46, 0.28, 0.12, 0.14]
        else:
            probs = [0.38, 0.33, 0.15, 0.14]
        return str(rng.choice(PAYMENT_METHODS, p=probs))

    def calc_fee(method: str, amount: float) -> float:
        pct, fixed = METHOD_FEES[method]
        return round(amount * pct + fixed, 2)

    refund_prob_map = {
        "CMP-01": 0.024,
        "CMP-02": 0.028,
        "CMP-03": 0.036,
        "CMP-04": 0.029,
        "CMP-05": 0.039,
    }

    # 1) Converted orders -> succeeded (or refunded), with ~11% preceded by a failed retry attempt
    for rec in conv_df.itertuples(index=False):
        method = pick_method(rec.campaign_id, rec.variant)
        amount = float(rec.order_value_usd)
        fee = calc_fee(method, amount)
        had_retry = rng.random() < 0.11

        if had_retry:
            reasons, r_probs = FAILURE_REASONS_BY_METHOD[method]
            reason = str(rng.choice(reasons, p=r_probs))
            fail_status = "declined" if reason in ("Issuer Declined", "Card Expired", "Risk Hold") else "failed"
            rows.append({
                "transaction_id": txn_id,
                "event_id": int(rec.event_id),
                "assignment_id": int(rec.assignment_id),
                "campaign_id": rec.campaign_id,
                "customer_id": int(rec.customer_id),
                "transaction_date": rec.event_date,
                "payment_method": method,
                "transaction_status": fail_status,
                "failure_reason": reason,
                "is_retry": 0,
                "retry_attempt": 0,
                "amount_usd": amount,
                "processing_fee_usd": 0.0,
            })
            txn_id += 1

        is_refund = rng.random() < refund_prob_map.get(rec.campaign_id, 0.028)
        rows.append({
            "transaction_id": txn_id,
            "event_id": int(rec.event_id),
            "assignment_id": int(rec.assignment_id),
            "campaign_id": rec.campaign_id,
            "customer_id": int(rec.customer_id),
            "transaction_date": rec.event_date,
            "payment_method": method,
            "transaction_status": "refunded" if is_refund else "succeeded",
            "failure_reason": "Customer Refund" if is_refund else None,
            "is_retry": 1 if had_retry else 0,
            "retry_attempt": 1 if had_retry else 0,
            "amount_usd": amount,
            "processing_fee_usd": round(fee * (0.25 if is_refund else 1.0), 2),
        })
        txn_id += 1

    # 2) Abandoned-at-payment attempts -> failed/declined, some with an unsuccessful retry
    for rec in fail_sample.itertuples(index=False):
        method = pick_method(rec.campaign_id, rec.variant)
        reasons, r_probs = FAILURE_REASONS_BY_METHOD[method]
        reason = str(rng.choice(reasons, p=r_probs))
        fail_status = "declined" if reason in ("Issuer Declined", "Card Expired", "Risk Hold") else "failed"
        amount = float(np.round(rng.lognormal(np.log(82.0) - 0.5 * 0.42**2, 0.42), 2))
        rows.append({
            "transaction_id": txn_id,
            "event_id": int(rec.event_id),
            "assignment_id": int(rec.assignment_id),
            "campaign_id": rec.campaign_id,
            "customer_id": int(rec.customer_id),
            "transaction_date": rec.event_date,
            "payment_method": method,
            "transaction_status": fail_status,
            "failure_reason": reason,
            "is_retry": 0,
            "retry_attempt": 0,
            "amount_usd": amount,
            "processing_fee_usd": 0.0,
        })
        txn_id += 1

        if rng.random() < 0.34:
            retry_reason = str(rng.choice(reasons, p=r_probs))
            retry_status = "declined" if retry_reason in ("Issuer Declined", "Card Expired", "Risk Hold") else "failed"
            rows.append({
                "transaction_id": txn_id,
                "event_id": int(rec.event_id),
                "assignment_id": int(rec.assignment_id),
                "campaign_id": rec.campaign_id,
                "customer_id": int(rec.customer_id),
                "transaction_date": rec.event_date,
                "payment_method": method,
                "transaction_status": retry_status,
                "failure_reason": retry_reason,
                "is_retry": 1,
                "retry_attempt": 1,
                "amount_usd": amount,
                "processing_fee_usd": 0.0,
            })
            txn_id += 1

    return pd.DataFrame(rows)


def main() -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(SEED)

    campaigns = build_campaigns()
    customers = generate_customers(rng, n_customers=42000)
    assignments, events = generate_experiments(rng, customers, campaigns)

    # Isolated RNG stream for payment transactions so A/B test metrics stay identical
    pay_rng = np.random.default_rng(SEED + 101)
    payments = generate_payment_transactions(pay_rng, assignments, events)

    campaigns.to_csv(RAW_DIR / "campaigns.csv", index=False)
    customers.to_csv(RAW_DIR / "customers.csv", index=False)
    assignments.to_csv(RAW_DIR / "experiment_assignments.csv", index=False)
    events.to_csv(RAW_DIR / "conversion_events.csv", index=False)
    payments.to_csv(RAW_DIR / "payment_transactions.csv", index=False)

    print(f"Generated datasets in {RAW_DIR}:")
    print(f"  campaigns:   {len(campaigns):,}")
    print(f"  customers:   {len(customers):,}")
    print(f"  assignments: {len(assignments):,}")
    print(f"  events:      {len(events):,}")
    print(f"  payments:    {len(payments):,}")


if __name__ == "__main__":
    main()
