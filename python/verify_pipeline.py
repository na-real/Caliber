"""Lightweight automated verification suite for the analytics pipeline."""

from __future__ import annotations

import json
import pathlib
import sqlite3

ROOT = pathlib.Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "marketing_analytics.db"
BI_DIR = ROOT / "bi_exports"
JSON_PATH = ROOT / "web" / "src" / "data" / "analytics.json"


def main() -> None:
    assert DB_PATH.exists(), "SQLite DB missing"
    assert JSON_PATH.exists(), "web analytics.json missing"

    conn = sqlite3.connect(DB_PATH)
    for tbl, min_rows in [
        ("campaigns", 5),
        ("customers", 40000),
        ("experiment_assignments", 80000),
        ("conversion_events", 80000),
        ("payment_transactions", 10000),
    ]:
        count = conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
        assert count >= min_rows, f"{tbl} has too few rows: {count}"
    conn.close()

    for csv_name in [
        "dim_campaigns.csv",
        "dim_segments.csv",
        "fact_experiments.csv",
        "fact_payments.csv",
        "fact_daily_trends.csv",
        "summary_ab_results.csv",
    ]:
        p = BI_DIR / csv_name
        assert p.exists() and p.stat().st_size > 100, f"BI export missing or empty: {csv_name}"

    data = json.loads(JSON_PATH.read_text(encoding="utf-8"))
    assert len(data["sql_queries"]) >= 20, f"Expected >=20 SQL queries, got {len(data['sql_queries'])}"
    assert "payments" in data and data["payments"]["kpis"]["total_attempts"] >= 10000, "Payments summary missing"
    exps = data["experiments"]
    assert len(exps) == 5
    decisions = {e["campaign_id"]: e["decision"] for e in exps}
    assert decisions["CMP-01"] == "SHIP", f"Expected CMP-01 SHIP, got {decisions['CMP-01']}"
    assert decisions["CMP-02"] == "SHIP", f"Expected CMP-02 SHIP, got {decisions['CMP-02']}"
    assert decisions["CMP-03"] == "HOLD", f"Expected CMP-03 HOLD (SRM), got {decisions['CMP-03']}"
    assert decisions["CMP-04"] == "EXTEND", f"Expected CMP-04 EXTEND, got {decisions['CMP-04']}"
    assert decisions["CMP-05"] == "KILL", f"Expected CMP-05 KILL, got {decisions['CMP-05']}"

    cmp3 = next(e for e in exps if e["campaign_id"] == "CMP-03")
    assert cmp3["srm"]["flagged"] is True, "CMP-03 SRM should be flagged"
    assert cmp3["simpsons_paradox"]["detected"] is True, "CMP-03 Simpson's Paradox should be detected"

    print("ALL VERIFICATION CHECKS PASSED:", decisions)


if __name__ == "__main__":
    main()
