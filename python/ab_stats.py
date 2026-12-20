"""
Rigorous A/B testing & statistical inference engine built on NumPy and SciPy.

Implements:
  - Two-proportion z-test (pooled variance for H0, unpooled for CI)
  - Wilson score 95% confidence intervals for conversion rates
  - Relative uplift delta-method 95% confidence interval
  - Welch's t-test for AOV and net ARPU
  - Chi-square Sample Ratio Mismatch (SRM) diagnostic
  - Post-hoc statistical power & Minimum Detectable Effect (MDE)
  - Benjamini-Hochberg FDR multiple-testing adjustment
  - Daily sequential peeking trajectory
  - Simpson's Paradox detector across customer tiers
"""

from __future__ import annotations

from typing import Any
import numpy as np
import pandas as pd
from scipy import stats


def wilson_ci(successes: int, trials: int, alpha: float = 0.05) -> tuple[float, float]:
    if trials <= 0:
        return (0.0, 0.0)
    z = stats.norm.ppf(1.0 - alpha / 2.0)
    p = successes / trials
    denom = 1.0 + (z**2) / trials
    center = (p + (z**2) / (2.0 * trials)) / denom
    half = (z * np.sqrt((p * (1.0 - p) + (z**2) / (4.0 * trials)) / trials)) / denom
    return (float(max(0.0, center - half)), float(min(1.0, center + half)))


def two_proportion_z_test(
    ctrl_conv: int,
    ctrl_n: int,
    treat_conv: int,
    treat_n: int,
    alpha: float = 0.05,
) -> dict[str, float]:
    p_c = ctrl_conv / ctrl_n if ctrl_n else 0.0
    p_t = treat_conv / treat_n if treat_n else 0.0
    diff = p_t - p_c
    rel_lift = (diff / p_c) if p_c > 0 else 0.0

    # Pooled SE under null hypothesis p_t = p_c
    p_pool = (ctrl_conv + treat_conv) / (ctrl_n + treat_n)
    se_pool = np.sqrt(p_pool * (1.0 - p_pool) * (1.0 / ctrl_n + 1.0 / treat_n))
    z_stat = diff / se_pool if se_pool > 0 else 0.0
    p_val = 2.0 * (1.0 - stats.norm.cdf(abs(z_stat)))

    # Unpooled SE for Wald confidence interval on absolute difference
    se_unpool = np.sqrt(p_c * (1.0 - p_c) / ctrl_n + p_t * (1.0 - p_t) / treat_n)
    z_crit = stats.norm.ppf(1.0 - alpha / 2.0)
    ci_abs_low = diff - z_crit * se_unpool
    ci_abs_high = diff + z_crit * se_unpool

    # Relative lift CI via Fieller / delta approximation
    if p_c > 0:
        se_rel = np.sqrt((p_t * (1.0 - p_t) / (treat_n * p_c**2)) + ((p_t**2) * (1.0 - p_c) / (ctrl_n * p_c**3)))
        ci_rel_low = rel_lift - z_crit * se_rel
        ci_rel_high = rel_lift + z_crit * se_rel
    else:
        ci_rel_low, ci_rel_high = 0.0, 0.0

    return {
        "ctrl_rate": float(p_c),
        "treat_rate": float(p_t),
        "abs_diff": float(diff),
        "rel_lift": float(rel_lift),
        "z_stat": float(z_stat),
        "p_value": float(p_val),
        "ci_abs_low": float(ci_abs_low),
        "ci_abs_high": float(ci_abs_high),
        "ci_rel_low": float(ci_rel_low),
        "ci_rel_high": float(ci_rel_high),
    }


def srm_chi_square_test(ctrl_assigned: int, treat_assigned: int, expected_treat_share: float = 0.50) -> dict[str, Any]:
    total = ctrl_assigned + treat_assigned
    expected = np.array([total * (1.0 - expected_treat_share), total * expected_treat_share])
    observed = np.array([ctrl_assigned, treat_assigned])
    chi2, p_val = stats.chisquare(f_obs=observed, f_exp=expected)
    observed_share = treat_assigned / total if total else 0.5
    flagged = bool(p_val < 0.01)
    return {
        "ctrl_assigned": int(ctrl_assigned),
        "treat_assigned": int(treat_assigned),
        "expected_treat_share": float(expected_treat_share),
        "observed_treat_share": float(observed_share),
        "chi2_stat": float(chi2),
        "p_value": float(p_val),
        "flagged": flagged,
    }


def statistical_power_and_mde(
    p_c: float,
    ctrl_n: int,
    treat_n: int,
    target_mde_rel: float,
    alpha: float = 0.05,
    desired_power: float = 0.80,
) -> dict[str, float]:
    """Compute achieved power for the target MDE and the actual MDE detectable at 80% power."""
    if ctrl_n <= 0 or treat_n <= 0 or p_c <= 0:
        return {"achieved_power": 0.0, "mde_rel_80pct": 0.0, "required_n_per_arm": 0.0}

    z_alpha = stats.norm.ppf(1.0 - alpha / 2.0)
    z_beta = stats.norm.ppf(desired_power)

    p_t_target = min(0.999, p_c * (1.0 + target_mde_rel))
    se_alt = np.sqrt(p_c * (1.0 - p_c) / ctrl_n + p_t_target * (1.0 - p_t_target) / treat_n)
    p_pool = (p_c * ctrl_n + p_t_target * treat_n) / (ctrl_n + treat_n)
    se_null = np.sqrt(p_pool * (1.0 - p_pool) * (1.0 / ctrl_n + 1.0 / treat_n))

    non_centrality = (abs(p_t_target - p_c) - z_alpha * se_null) / max(se_alt, 1e-12)
    achieved_power = float(stats.norm.cdf(non_centrality))

    # Approximate MDE (relative) detectable at desired power with current sample sizes
    se_base = np.sqrt(p_c * (1.0 - p_c) * (1.0 / ctrl_n + 1.0 / treat_n))
    mde_abs = (z_alpha + z_beta) * se_base
    mde_rel = mde_abs / p_c

    # Required n per arm for 80% power to detect target_mde_rel
    diff = abs(p_t_target - p_c)
    if diff > 0:
        req_n = ((z_alpha + z_beta) ** 2 * (p_c * (1.0 - p_c) + p_t_target * (1.0 - p_t_target))) / (diff**2)
    else:
        req_n = 0.0

    return {
        "achieved_power": float(np.clip(achieved_power, 0.0, 1.0)),
        "mde_rel_80pct": float(mde_rel),
        "required_n_per_arm": float(np.ceil(req_n)),
    }


def welch_t_test(ctrl_vals: np.ndarray, treat_vals: np.ndarray) -> dict[str, float]:
    ctrl_vals = ctrl_vals[~np.isnan(ctrl_vals)]
    treat_vals = treat_vals[~np.isnan(treat_vals)]
    if len(ctrl_vals) < 2 or len(treat_vals) < 2:
        return {"ctrl_mean": 0.0, "treat_mean": 0.0, "diff": 0.0, "rel_lift": 0.0, "t_stat": 0.0, "p_value": 1.0}
    t_stat, p_val = stats.ttest_ind(treat_vals, ctrl_vals, equal_var=False)
    m_c = float(np.mean(ctrl_vals))
    m_t = float(np.mean(treat_vals))
    diff = m_t - m_c
    return {
        "ctrl_mean": m_c,
        "treat_mean": m_t,
        "diff": float(diff),
        "rel_lift": float(diff / m_c) if m_c != 0 else 0.0,
        "t_stat": float(t_stat),
        "p_value": float(p_val),
    }


def benjamini_hochberg(p_values: list[float]) -> list[float]:
    """Return Benjamini-Hochberg FDR-adjusted q-values in original order."""
    m = len(p_values)
    if m == 0:
        return []
    order = np.argsort(p_values)
    ranked = np.array([p_values[i] for i in order], dtype=float)
    q = ranked * m / np.arange(1, m + 1)
    # Enforce monotonicity from largest to smallest
    q = np.minimum.accumulate(q[::-1])[::-1]
    q = np.clip(q, 0.0, 1.0)
    out = [0.0] * m
    for idx, val in zip(order, q):
        out[int(idx)] = float(val)
    return out


def compute_daily_trajectory(df_cmp: pd.DataFrame) -> list[dict[str, Any]]:
    """Compute daily conversion rate & cumulative peeking p-value trajectory."""
    daily = (
        df_cmp[df_cmp["exposed"] == 1]
        .groupby(["event_date", "variant"], as_index=False)
        .agg(n=("exposed", "sum"), conv=("converted", "sum"), net_rev=("net_revenue_usd", "sum"))
        .sort_values("event_date")
    )
    dates = sorted(daily["event_date"].unique())
    cum_c_n = cum_c_conv = cum_t_n = cum_t_conv = 0
    rows: list[dict[str, Any]] = []

    for d in dates:
        sub = daily[daily["event_date"] == d]
        c_row = sub[sub["variant"] == "control"]
        t_row = sub[sub["variant"] == "treatment"]
        c_n = int(c_row["n"].sum())
        c_conv = int(c_row["conv"].sum())
        t_n = int(t_row["n"].sum())
        t_conv = int(t_row["conv"].sum())
        c_rev = float(c_row["net_rev"].sum())
        t_rev = float(t_row["net_rev"].sum())

        cum_c_n += c_n
        cum_c_conv += c_conv
        cum_t_n += t_n
        cum_t_conv += t_conv

        z_res = two_proportion_z_test(cum_c_conv, max(1, cum_c_n), cum_t_conv, max(1, cum_t_n))
        rows.append({
            "date": d,
            "ctrl_daily_cvr": round(c_conv / c_n * 100.0, 3) if c_n else 0.0,
            "treat_daily_cvr": round(t_conv / t_n * 100.0, 3) if t_n else 0.0,
            "ctrl_cum_cvr": round(z_res["ctrl_rate"] * 100.0, 3),
            "treat_cum_cvr": round(z_res["treat_rate"] * 100.0, 3),
            "cum_rel_lift_pct": round(z_res["rel_lift"] * 100.0, 2),
            "cum_p_value": round(z_res["p_value"], 5),
            "cum_ci_low_pct": round(z_res["ci_rel_low"] * 100.0, 2),
            "cum_ci_high_pct": round(z_res["ci_rel_high"] * 100.0, 2),
            "ctrl_net_rev": round(c_rev, 2),
            "treat_net_rev": round(t_rev, 2),
        })
    return rows


def detect_simpsons_paradox(df_cmp: pd.DataFrame, aggregate_lift: float) -> dict[str, Any]:
    """Check whether conversion lift reverses sign inside customer tier subgroups."""
    sub = df_cmp[df_cmp["exposed"] == 1]
    tiers = []
    for tier, g in sub.groupby("customer_tier"):
        c = g[g["variant"] == "control"]
        t = g[g["variant"] == "treatment"]
        c_n, c_conv = int(len(c)), int(c["converted"].sum())
        t_n, t_conv = int(len(t)), int(t["converted"].sum())
        res = two_proportion_z_test(c_conv, max(1, c_n), t_conv, max(1, t_n))
        tiers.append({
            "tier": tier,
            "ctrl_n": c_n,
            "treat_n": t_n,
            "treat_share_pct": round(t_n / max(1, c_n + t_n) * 100.0, 1),
            "ctrl_cvr_pct": round(res["ctrl_rate"] * 100.0, 2),
            "treat_cvr_pct": round(res["treat_rate"] * 100.0, 2),
            "rel_lift_pct": round(res["rel_lift"] * 100.0, 2),
            "p_value": round(res["p_value"], 4),
        })
    signs = [1 if r["rel_lift_pct"] > 0 else -1 for r in tiers if abs(r["rel_lift_pct"]) > 0.2]
    agg_sign = 1 if aggregate_lift > 0 else -1
    paradox = bool(len(signs) > 0 and all(s == -agg_sign for s in signs))
    return {
        "detected": paradox,
        "tiers": sorted(tiers, key=lambda x: ["New", "Occasional", "Power User"].index(x["tier"])),
    }


def analyze_all_experiments(
    campaigns: pd.DataFrame,
    full_df: pd.DataFrame,
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    raw_p_values: list[float] = []

    for _, cmp_row in campaigns.iterrows():
        cid = cmp_row["campaign_id"]
        df_cmp = full_df[full_df["campaign_id"] == cid]
        df_exp = df_cmp[df_cmp["exposed"] == 1]

        ctrl_all = df_cmp[df_cmp["variant"] == "control"]
        treat_all = df_cmp[df_cmp["variant"] == "treatment"]
        ctrl = df_exp[df_exp["variant"] == "control"]
        treat = df_exp[df_exp["variant"] == "treatment"]

        c_n, c_conv = int(len(ctrl)), int(ctrl["converted"].sum())
        t_n, t_conv = int(len(treat)), int(treat["converted"].sum())

        z_res = two_proportion_z_test(c_conv, c_n, t_conv, t_n, alpha=float(cmp_row["alpha"]))
        c_wilson = wilson_ci(c_conv, c_n)
        t_wilson = wilson_ci(t_conv, t_n)
        srm = srm_chi_square_test(len(ctrl_all), len(treat_all), float(cmp_row["expected_split"]))
        power_res = statistical_power_and_mde(
            z_res["ctrl_rate"], c_n, t_n, float(cmp_row["target_mde_rel"]), float(cmp_row["alpha"])
        )

        # Revenue & AOV tests (Welch's t-test)
        aov_test = welch_t_test(
            ctrl.loc[ctrl["converted"] == 1, "order_value_usd"].to_numpy(),
            treat.loc[treat["converted"] == 1, "order_value_usd"].to_numpy(),
        )
        arpu_test = welch_t_test(
            ctrl["net_revenue_usd"].to_numpy(),
            treat["net_revenue_usd"].to_numpy(),
        )

        # Funnel stage counts (per arm)
        funnel = {
            "control": {
                "assigned": int(len(ctrl_all)),
                "exposed": c_n,
                "viewed": int(ctrl["viewed"].sum()),
                "clicked": int(ctrl["clicked"].sum()),
                "converted": c_conv,
                "retained_30d": int(ctrl["retained_30d"].sum()),
            },
            "treatment": {
                "assigned": int(len(treat_all)),
                "exposed": t_n,
                "viewed": int(treat["viewed"].sum()),
                "clicked": int(treat["clicked"].sum()),
                "converted": t_conv,
                "retained_30d": int(treat["retained_30d"].sum()),
            },
        }

        # Retention comparison
        c_ret_rate = float(ctrl["retained_30d"].sum() / c_conv) if c_conv else 0.0
        t_ret_rate = float(treat["retained_30d"].sum() / t_conv) if t_conv else 0.0

        # Financial metrics
        ctrl_net_rev = float(ctrl["net_revenue_usd"].sum())
        treat_net_rev = float(treat["net_revenue_usd"].sum())
        total_net_rev = ctrl_net_rev + treat_net_rev
        total_discount = float(df_exp["discount_usd"].sum())
        budget = float(cmp_row["budget_usd"])
        incremental_net_rev = (arpu_test["treat_mean"] - arpu_test["ctrl_mean"]) * t_n
        roas = total_net_rev / (budget + total_discount) if (budget + total_discount) > 0 else 0.0

        # Segment breakdown (Region x Device)
        segments = []
        for (region, device), g in df_exp.groupby(["region", "device_type"]):
            gc = g[g["variant"] == "control"]
            gt = g[g["variant"] == "treatment"]
            sz = two_proportion_z_test(int(gc["converted"].sum()), max(1, len(gc)), int(gt["converted"].sum()), max(1, len(gt)))
            segments.append({
                "region": region,
                "device_type": device,
                "ctrl_n": int(len(gc)),
                "treat_n": int(len(gt)),
                "ctrl_cvr_pct": round(sz["ctrl_rate"] * 100.0, 2),
                "treat_cvr_pct": round(sz["treat_rate"] * 100.0, 2),
                "rel_lift_pct": round(sz["rel_lift"] * 100.0, 2),
                "p_value": round(sz["p_value"], 4),
            })

        paradox = detect_simpsons_paradox(df_cmp, z_res["rel_lift"] * 100.0)
        trajectory = compute_daily_trajectory(df_cmp)

        raw_p_values.append(z_res["p_value"])
        results.append({
            "campaign_id": cid,
            "name": cmp_row["name"],
            "short_name": cmp_row["short_name"],
            "channel": cmp_row["channel"],
            "objective": cmp_row["objective"],
            "hypothesis": cmp_row["hypothesis"],
            "primary_metric": cmp_row["primary_metric"],
            "guardrail_metric": cmp_row["guardrail_metric"],
            "start_date": cmp_row["start_date"],
            "end_date": cmp_row["end_date"],
            "budget_usd": budget,
            "control_label": cmp_row["control_label"],
            "variant_label": cmp_row["variant_label"],
            "target_mde_rel_pct": round(float(cmp_row["target_mde_rel"]) * 100.0, 1),
            "sample": {
                "total_assigned": int(len(df_cmp)),
                "total_exposed": int(len(df_exp)),
                "ctrl_exposed": c_n,
                "treat_exposed": t_n,
                "ctrl_conv": c_conv,
                "treat_conv": t_conv,
            },
            "conversion": {
                "ctrl_cvr_pct": round(z_res["ctrl_rate"] * 100.0, 3),
                "treat_cvr_pct": round(z_res["treat_rate"] * 100.0, 3),
                "ctrl_ci_low_pct": round(c_wilson[0] * 100.0, 3),
                "ctrl_ci_high_pct": round(c_wilson[1] * 100.0, 3),
                "treat_ci_low_pct": round(t_wilson[0] * 100.0, 3),
                "treat_ci_high_pct": round(t_wilson[1] * 100.0, 3),
                "abs_diff_pp": round(z_res["abs_diff"] * 100.0, 3),
                "rel_lift_pct": round(z_res["rel_lift"] * 100.0, 2),
                "ci_rel_low_pct": round(z_res["ci_rel_low"] * 100.0, 2),
                "ci_rel_high_pct": round(z_res["ci_rel_high"] * 100.0, 2),
                "z_stat": round(z_res["z_stat"], 3),
                "p_value": float(round(z_res["p_value"], 6)),
            },
            "srm": srm,
            "power": {
                "achieved_power_pct": round(power_res["achieved_power"] * 100.0, 1),
                "mde_rel_80pct": round(power_res["mde_rel_80pct"] * 100.0, 2),
                "required_n_per_arm": int(power_res["required_n_per_arm"]),
            },
            "aov": {
                "ctrl_usd": round(aov_test["ctrl_mean"], 2),
                "treat_usd": round(aov_test["treat_mean"], 2),
                "rel_lift_pct": round(aov_test["rel_lift"] * 100.0, 2),
                "t_stat": round(aov_test["t_stat"], 3),
                "p_value": round(aov_test["p_value"], 5),
            },
            "arpu": {
                "ctrl_usd": round(arpu_test["ctrl_mean"], 3),
                "treat_usd": round(arpu_test["treat_mean"], 3),
                "diff_usd": round(arpu_test["diff"], 3),
                "rel_lift_pct": round(arpu_test["rel_lift"] * 100.0, 2),
                "t_stat": round(arpu_test["t_stat"], 3),
                "p_value": round(arpu_test["p_value"], 5),
            },
            "retention_30d": {
                "ctrl_pct": round(c_ret_rate * 100.0, 1),
                "treat_pct": round(t_ret_rate * 100.0, 1),
                "delta_pp": round((t_ret_rate - c_ret_rate) * 100.0, 1),
            },
            "financials": {
                "ctrl_net_rev_usd": round(ctrl_net_rev, 2),
                "treat_net_rev_usd": round(treat_net_rev, 2),
                "total_net_rev_usd": round(total_net_rev, 2),
                "promo_cost_usd": round(total_discount, 2),
                "incremental_net_rev_usd": round(incremental_net_rev, 2),
                "roas": round(roas, 2),
            },
            "funnel": funnel,
            "simpsons_paradox": paradox,
            "segments": segments,
            "trajectory": trajectory,
        })

    # Multiple-testing correction across the 5 primary hypotheses
    q_values = benjamini_hochberg(raw_p_values)
    for exp, q_val in zip(results, q_values):
        exp["conversion"]["fdr_q_value"] = float(round(q_val, 6))
        exp["conversion"]["sig_raw_05"] = bool(exp["conversion"]["p_value"] < 0.05)
        exp["conversion"]["sig_fdr_05"] = bool(q_val < 0.05)

    return results
