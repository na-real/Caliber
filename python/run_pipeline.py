"""
End-to-end analytics pipeline:
  1. Generates realistic synthetic campaign & experiment datasets (if missing or forced)
  2. Loads normalized tables into SQLite (data/marketing_analytics.db)
  3. Executes all analytical SQL queries in sql/
  4. Runs rigorous SciPy A/B testing & statistical diagnostics
  5. Exports Tableau & Power BI ready CSV files into bi_exports/
  6. Writes web/src/data/analytics.json powering the interactive 3D web dashboard
"""

from __future__ import annotations

import json
import pathlib
import sqlite3
import sys
from datetime import datetime, timezone

import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from data.generate_data import main as generate_raw_data
from python.ab_stats import analyze_all_experiments
from python.business_insights import classify_and_recommend

RAW_DIR = ROOT / "data" / "raw"
DB_PATH = ROOT / "data" / "marketing_analytics.db"
SQL_DIR = ROOT / "sql"
BI_DIR = ROOT / "bi_exports"
WEB_DATA_PATH = ROOT / "web" / "src" / "data" / "analytics.json"


def load_sqlite(campaigns: pd.DataFrame, customers: pd.DataFrame, assignments: pd.DataFrame, events: pd.DataFrame) -> sqlite3.Connection:
    if DB_PATH.exists():
        DB_PATH.unlink()
    conn = sqlite3.connect(DB_PATH)
    schema_sql = (SQL_DIR / "01_schema.sql").read_text(encoding="utf-8")
    conn.executescript(schema_sql)

    campaigns.to_sql("campaigns", conn, if_exists="append", index=False)
    customers.to_sql("customers", conn, if_exists="append", index=False)
    assignments.to_sql("experiment_assignments", conn, if_exists="append", index=False)
    events.to_sql("conversion_events", conn, if_exists="append", index=False)
    conn.commit()
    return conn


def run_sql_library(conn: sqlite3.Connection) -> dict[str, dict]:
    sql_files = [
        ("campaign_kpis", "02_campaign_kpis.sql", "Campaign KPIs & ROAS"),
        ("ab_test_summary", "03_ab_test_summary.sql", "Control vs. Treatment Summary"),
        ("cohort_retention", "04_cohort_retention.sql", "Monthly Cohort Retention"),
        ("funnel_attribution", "05_funnel_attribution.sql", "Multi-Stage Funnel Drop-Off"),
        ("segment_breakdown", "06_segment_breakdown.sql", "Region x Device Segment Lift"),
    ]
    out = {}
    for key, filename, title in sql_files:
        query_text = (SQL_DIR / filename).read_text(encoding="utf-8")
        df = pd.read_sql_query(query_text, conn)
        clean_rows = df.astype(object).where(pd.notna(df), None).to_dict(orient="records")
        out[key] = {
            "title": title,
            "filename": f"sql/{filename}",
            "sql": query_text.strip(),
            "columns": list(df.columns),
            "rows": clean_rows,
        }
    return out


def export_bi_files(
    campaigns: pd.DataFrame,
    full_df: pd.DataFrame,
    experiments: list[dict],
) -> None:
    BI_DIR.mkdir(parents=True, exist_ok=True)

    # dim_campaigns
    campaigns.to_csv(BI_DIR / "dim_campaigns.csv", index=False)

    # dim_segments
    seg_dim = (
        full_df[["region", "device_type", "customer_tier"]]
        .drop_duplicates()
        .sort_values(["region", "device_type", "customer_tier"])
        .reset_index(drop=True)
    )
    seg_dim.insert(0, "segment_id", [f"SEG-{i+1:02d}" for i in range(len(seg_dim))])
    seg_dim.to_csv(BI_DIR / "dim_segments.csv", index=False)

    # fact_experiments (aggregated by campaign, variant, region, device, tier for fast BI slicing)
    fact_exp = (
        full_df.groupby(
            ["campaign_id", "variant", "region", "device_type", "customer_tier"],
            as_index=False,
        )
        .agg(
            users_assigned=("assignment_id", "count"),
            users_exposed=("exposed", "sum"),
            impressions=("viewed", "sum"),
            clicks=("clicked", "sum"),
            conversions=("converted", "sum"),
            retained_30d=("retained_30d", "sum"),
            gross_volume_usd=("order_value_usd", "sum"),
            discount_usd=("discount_usd", "sum"),
            net_revenue_usd=("net_revenue_usd", "sum"),
        )
    )
    fact_exp.to_csv(BI_DIR / "fact_experiments.csv", index=False)

    # fact_daily_trends
    daily_rows = []
    for exp in experiments:
        for t in exp["trajectory"]:
            daily_rows.append({"campaign_id": exp["campaign_id"], "short_name": exp["short_name"], **t})
    pd.DataFrame(daily_rows).to_csv(BI_DIR / "fact_daily_trends.csv", index=False)

    # summary_ab_results
    summary_rows = []
    for exp in experiments:
        summary_rows.append({
            "campaign_id": exp["campaign_id"],
            "name": exp["name"],
            "channel": exp["channel"],
            "decision": exp["decision"],
            "budget_usd": exp["budget_usd"],
            "ctrl_exposed": exp["sample"]["ctrl_exposed"],
            "treat_exposed": exp["sample"]["treat_exposed"],
            "ctrl_cvr_pct": exp["conversion"]["ctrl_cvr_pct"],
            "treat_cvr_pct": exp["conversion"]["treat_cvr_pct"],
            "rel_lift_pct": exp["conversion"]["rel_lift_pct"],
            "ci_rel_low_pct": exp["conversion"]["ci_rel_low_pct"],
            "ci_rel_high_pct": exp["conversion"]["ci_rel_high_pct"],
            "z_stat": exp["conversion"]["z_stat"],
            "p_value": exp["conversion"]["p_value"],
            "fdr_q_value": exp["conversion"]["fdr_q_value"],
            "srm_flagged": exp["srm"]["flagged"],
            "srm_p_value": exp["srm"]["p_value"],
            "achieved_power_pct": exp["power"]["achieved_power_pct"],
            "aov_ctrl_usd": exp["aov"]["ctrl_usd"],
            "aov_treat_usd": exp["aov"]["treat_usd"],
            "aov_rel_lift_pct": exp["aov"]["rel_lift_pct"],
            "incremental_net_rev_usd": exp["financials"]["incremental_net_rev_usd"],
            "roas": exp["financials"]["roas"],
        })
    pd.DataFrame(summary_rows).to_csv(BI_DIR / "summary_ab_results.csv", index=False)


def main() -> None:
    if not (RAW_DIR / "customers.csv").exists():
        generate_raw_data()

    campaigns = pd.read_csv(RAW_DIR / "campaigns.csv")
    customers = pd.read_csv(RAW_DIR / "customers.csv")
    assignments = pd.read_csv(RAW_DIR / "experiment_assignments.csv")
    events = pd.read_csv(RAW_DIR / "conversion_events.csv")

    conn = load_sqlite(campaigns, customers, assignments, events)
    sql_outputs = run_sql_library(conn)

    # Joined analytical frame for Python/SciPy inference
    full_df = pd.read_sql_query(
        """
        SELECT
            ea.assignment_id,
            ea.campaign_id,
            ea.customer_id,
            ea.variant,
            ea.assigned_date,
            ea.exposed,
            cu.region,
            cu.device_type,
            cu.customer_tier,
            cu.signup_cohort,
            cu.acquisition_src,
            ce.event_date,
            ce.viewed,
            ce.clicked,
            ce.converted,
            ce.retained_30d,
            ce.order_value_usd,
            ce.discount_usd,
            ce.net_revenue_usd
        FROM experiment_assignments ea
        JOIN customers cu         ON cu.customer_id = ea.customer_id
        JOIN conversion_events ce ON ce.assignment_id = ea.assignment_id
        """,
        conn,
    )
    conn.close()

    experiments = analyze_all_experiments(campaigns, full_df)
    recommendations = classify_and_recommend(experiments)
    export_bi_files(campaigns, full_df, experiments)

    # Build 3D Region x Channel lift matrix for the interactive 3D terrain view
    matrix_rows = []
    for region in sorted(full_df["region"].unique()):
        for ch in campaigns["channel"].tolist():
            sub = full_df[(full_df["region"] == region) & (full_df["exposed"] == 1)]
            cid = campaigns.loc[campaigns["channel"] == ch, "campaign_id"].iloc[0]
            sub = sub[sub["campaign_id"] == cid]
            gc = sub[sub["variant"] == "control"]
            gt = sub[sub["variant"] == "treatment"]
            c_rate = gc["converted"].mean() if len(gc) else 0.0
            t_rate = gt["converted"].mean() if len(gt) else 0.0
            rel_lift = ((t_rate - c_rate) / c_rate * 100.0) if c_rate > 0 else 0.0
            matrix_rows.append({
                "region": region,
                "channel": ch,
                "campaign_id": cid,
                "ctrl_cvr_pct": round(float(c_rate * 100.0), 2),
                "treat_cvr_pct": round(float(t_rate * 100.0), 2),
                "rel_lift_pct": round(float(rel_lift), 2),
                "net_rev_usd": round(float(sub["net_revenue_usd"].sum()), 2),
                "users": int(len(sub)),
            })

    # Portfolio-level overview KPIs
    total_exposed = int(full_df["exposed"].sum())
    total_conversions = int(full_df["converted"].sum())
    total_net_rev = float(full_df["net_revenue_usd"].sum())
    total_budget = float(campaigns["budget_usd"].sum())
    total_discount = float(full_df["discount_usd"].sum())
    winners = sum(1 for e in experiments if e["decision"] == "SHIP")
    srm_alerts = sum(1 for e in experiments if e["srm"]["flagged"])
    annual_opportunity = sum(r["projected_annual_impact_usd"] for r in recommendations if r["decision"] == "SHIP")

    payload = {
        "meta": {
            "project": "Caliber — Marketing Campaign Analytics & A/B Testing Workbench",
            "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            "window": "2026-02-01 to 2026-02-28 (28 days)",
            "engine": "SQLite 3 + Python 3.13 (pandas, numpy, scipy)",
            "total_customers": int(len(customers)),
            "total_assignments": int(len(assignments)),
        },
        "overview": {
            "total_exposed": total_exposed,
            "total_conversions": total_conversions,
            "blended_cvr_pct": round(total_conversions / max(1, total_exposed) * 100.0, 2),
            "total_net_rev_usd": round(total_net_rev, 2),
            "total_spend_usd": round(total_budget + total_discount, 2),
            "blended_roas": round(total_net_rev / max(1.0, total_budget + total_discount), 2),
            "experiments_count": len(experiments),
            "ship_winners": winners,
            "srm_alerts": srm_alerts,
            "projected_annual_lift_usd": round(annual_opportunity, 2),
        },
        "experiments": experiments,
        "recommendations": recommendations,
        "region_channel_matrix": matrix_rows,
        "sql_queries": sql_outputs,
        "bi_files": [
            {"file": "bi_exports/fact_experiments.csv", "desc": "Star-schema fact table sliced by campaign, variant, region, device, tier"},
            {"file": "bi_exports/fact_daily_trends.csv", "desc": "28-day cumulative conversion, CI bounds, and peeking p-value series"},
            {"file": "bi_exports/summary_ab_results.csv", "desc": "Executive A/B test summary with z-stats, FDR q-values, SRM, power, ROAS"},
            {"file": "bi_exports/dim_campaigns.csv", "desc": "Campaign metadata, hypotheses, guardrails, and budgets"},
            {"file": "bi_exports/dim_segments.csv", "desc": "Unique customer segment dimension lookup table"},
        ],
    }

    WEB_DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    WEB_DATA_PATH.write_text(json.dumps(payload, indent=2, allow_nan=False), encoding="utf-8")

    print("Pipeline complete!")
    print(f"  SQLite DB: {DB_PATH}")
    print(f"  BI Exports: {BI_DIR}")
    print(f"  Web JSON:  {WEB_DATA_PATH} ({WEB_DATA_PATH.stat().st_size / 1024:.1f} KB)")
    for exp in experiments:
        print(
            f"  [{exp['decision']:6s}] {exp['campaign_id']} {exp['short_name']:18s} | "
            f"CVR {exp['conversion']['ctrl_cvr_pct']:.2f}% -> {exp['conversion']['treat_cvr_pct']:.2f}% "
            f"({exp['conversion']['rel_lift_pct']:+.2f}%) | p={exp['conversion']['p_value']:.4g} | "
            f"SRM={'FLAG' if exp['srm']['flagged'] else 'OK'}"
        )


if __name__ == "__main__":
    main()
