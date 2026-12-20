"""
Automated Weekly Executive Digest Generator for PayPulse.

Reads the latest processed analytics payload (web/src/data/analytics.json)
and writes clean Markdown and standalone HTML executive reports to reports/.

Usage:
    python python/generate_report.py
"""

from __future__ import annotations

import html
import json
import pathlib
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parent.parent
ANALYTICS_JSON = ROOT / "web" / "src" / "data" / "analytics.json"
REPORTS_DIR = ROOT / "reports"


def _fmt_usd(val: float) -> str:
    sign = "-" if val < 0 else ""
    return f"{sign}${abs(val):,.2f}"


def build_markdown(data: dict) -> str:
    meta = data["meta"]
    ov = data["overview"]
    pay_kpis = data["payments"]["kpis"]
    exps = data["experiments"]
    methods = data["payments"]["methods"]
    failures = data["payments"]["failure_reasons"][:5]
    rfm = data["payments"]["rfm_segments"]

    lines = [
        "# PayPulse — Automated Weekly Executive Digest",
        "",
        f"**Generated:** {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}  ",
        f"**Reporting Window:** {meta['window']}  ",
        f"**Engine:** {meta['engine']}",
        "",
        "---",
        "",
        "## 1. Portfolio Snapshot",
        "",
        "| Metric | Value |",
        "| :--- | ---: |",
        f"| Exposed Experiment Users | {ov['total_exposed']:,} |",
        f"| Blended Conversion Rate | {ov['blended_cvr_pct']:.2f}% |",
        f"| Net Marketing Revenue | {_fmt_usd(ov['total_net_rev_usd'])} |",
        f"| Blended ROAS | {ov['blended_roas']:.2f}x |",
        f"| Ship Winners | {ov['ship_winners']} / {ov['experiments_count']} |",
        f"| SRM Quality Alerts | {ov['srm_alerts']} |",
        f"| Projected Annual Lift (SHIP) | {_fmt_usd(ov['projected_annual_lift_usd'])} |",
        f"| Payment Attempts | {pay_kpis['total_attempts']:,} |",
        f"| Payment Success Rate | {pay_kpis['success_rate_pct']:.2f}% |",
        f"| Succeeded GMV | {_fmt_usd(pay_kpis['succeeded_gmv_usd'])} |",
        f"| Retry Recovery Rate | {pay_kpis['retry_recovery_rate_pct']:.2f}% |",
        f"| Recovered GMV via Retries | {_fmt_usd(pay_kpis['recovered_gmv_usd'])} |",
        "",
        "## 2. A/B Experiment Scoreboard",
        "",
        "| Campaign | Channel | Decision | Ctrl CVR | Treat CVR | Rel Lift | p-value | FDR q | SRM |",
        "| :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: | :---: |",
    ]
    for e in exps:
        c = e["conversion"]
        srm = "FLAG" if e["srm"]["flagged"] else "OK"
        lines.append(
            f"| **{e['campaign_id']}** {e['short_name']} | {e['channel']} | `{e['decision']}` | "
            f"{c['ctrl_cvr_pct']:.2f}% | {c['treat_cvr_pct']:.2f}% | {c['rel_lift_pct']:+.2f}% | "
            f"{c['p_value']:.4g} | {c['fdr_q_value']:.4g} | {srm} |"
        )

    lines.extend([
        "",
        "## 3. Payment Method Reliability",
        "",
        "| Payment Method | Attempts | Success % | Failure % | Refund % | Succeeded GMV | Avg Ticket |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ])
    for m in methods:
        lines.append(
            f"| {m['payment_method']} | {int(m['total_attempts']):,} | {m['success_rate_pct']:.2f}% | "
            f"{m['failure_rate_pct']:.2f}% | {m['refund_rate_pct']:.2f}% | "
            f"{_fmt_usd(m['succeeded_gmv_usd'])} | {_fmt_usd(m['avg_ticket_usd'])} |"
        )

    lines.extend([
        "",
        "## 4. Top Payment Failure Reasons",
        "",
        "| Reason | Status | Failures | Share | GMV at Risk |",
        "| :--- | :--- | ---: | ---: | ---: |",
    ])
    for f in failures:
        lines.append(
            f"| {f['failure_reason']} | `{f['transaction_status']}` | {int(f['failure_count']):,} | "
            f"{f['share_of_failures_pct']:.2f}% | {_fmt_usd(f['attempted_gmv_at_risk_usd'])} |"
        )

    lines.extend([
        "",
        "## 5. Customer RFM Snapshot",
        "",
        "| Segment | Customers | Share | Avg Txns | Avg GMV | Total GMV |",
        "| :--- | ---: | ---: | ---: | ---: | ---: |",
    ])
    for r in rfm:
        lines.append(
            f"| {r['rfm_segment']} | {int(r['customers']):,} | {r['share_pct']:.1f}% | "
            f"{r['avg_txns']:.2f} | {_fmt_usd(r['avg_gmv_usd'])} | {_fmt_usd(r['total_gmv_usd'])} |"
        )

    lines.extend([
        "",
        "## 6. Recommended Actions",
        "",
    ])
    for rec in data["recommendations"]:
        lines.append(f"- **`{rec['decision']}` {rec['campaign_id']} ({rec['short_name']})**: {rec['headline']}")

    lines.append("")
    return "\n".join(lines)


def build_html(data: dict) -> str:
    ov = data["overview"]
    pk = data["payments"]["kpis"]
    exp_rows = "".join(
        f"<tr><td><strong>{html.escape(e['campaign_id'])}</strong> {html.escape(e['short_name'])}</td>"
        f"<td>{html.escape(e['decision'])}</td>"
        f"<td style='text-align:right'>{e['conversion']['ctrl_cvr_pct']:.2f}%</td>"
        f"<td style='text-align:right'>{e['conversion']['treat_cvr_pct']:.2f}%</td>"
        f"<td style='text-align:right'>{e['conversion']['rel_lift_pct']:+.2f}%</td>"
        f"<td style='text-align:right'>{e['conversion']['p_value']:.4g}</td>"
        f"<td style='text-align:center'>{'FLAG' if e['srm']['flagged'] else 'OK'}</td></tr>"
        for e in data["experiments"]
    )
    pay_rows = "".join(
        f"<tr><td>{html.escape(str(m['payment_method']))}</td>"
        f"<td style='text-align:right'>{int(m['total_attempts']):,}</td>"
        f"<td style='text-align:right'>{m['success_rate_pct']:.2f}%</td>"
        f"<td style='text-align:right'>{m['failure_rate_pct']:.2f}%</td>"
        f"<td style='text-align:right'>{_fmt_usd(m['succeeded_gmv_usd'])}</td></tr>"
        for m in data["payments"]["methods"]
    )
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>PayPulse Weekly Executive Digest</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: #f6f7f9; color: #0f172a; margin: 0; padding: 32px; }}
  .wrap {{ max-width: 960px; margin: 0 auto; background: #ffffff; border: 1px solid #e2e8f0; border-radius: 12px; padding: 32px; }}
  h1 {{ margin: 0 0 4px; color: #003087; font-size: 22px; }}
  .sub {{ color: #64748b; font-size: 13px; margin-bottom: 24px; }}
  .grid {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-bottom: 24px; }}
  .card {{ background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 12px; }}
  .label {{ font-size: 11px; color: #64748b; text-transform: uppercase; letter-spacing: .04em; }}
  .val {{ font-size: 18px; font-weight: 700; color: #0f172a; margin-top: 4px; }}
  h2 {{ font-size: 15px; color: #003087; margin: 24px 0 8px; border-bottom: 1px solid #e2e8f0; padding-bottom: 6px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
  th, td {{ padding: 8px 10px; border-bottom: 1px solid #f1f5f9; text-align: left; }}
  th {{ font-size: 11px; text-transform: uppercase; color: #475569; background: #f8fafc; }}
</style>
</head>
<body>
  <div class="wrap">
    <h1>PayPulse — Weekly Executive Digest</h1>
    <div class="sub">{html.escape(data['meta']['window'])} · Generated {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}</div>
    <div class="grid">
      <div class="card"><div class="label">Succeeded GMV</div><div class="val">{_fmt_usd(pk['succeeded_gmv_usd'])}</div></div>
      <div class="card"><div class="label">Payment Success</div><div class="val">{pk['success_rate_pct']:.2f}%</div></div>
      <div class="card"><div class="label">Blended ROAS</div><div class="val">{ov['blended_roas']:.2f}x</div></div>
      <div class="card"><div class="label">Projected Annual Lift</div><div class="val">{_fmt_usd(ov['projected_annual_lift_usd'])}</div></div>
    </div>
    <h2>A/B Experiment Scoreboard</h2>
    <table><thead><tr><th>Campaign</th><th>Decision</th><th style='text-align:right'>Ctrl CVR</th><th style='text-align:right'>Treat CVR</th><th style='text-align:right'>Lift</th><th style='text-align:right'>p-value</th><th style='text-align:center'>SRM</th></tr></thead><tbody>{exp_rows}</tbody></table>
    <h2>Payment Method Reliability</h2>
    <table><thead><tr><th>Method</th><th style='text-align:right'>Attempts</th><th style='text-align:right'>Success</th><th style='text-align:right'>Failure</th><th style='text-align:right'>Succeeded GMV</th></tr></thead><tbody>{pay_rows}</tbody></table>
  </div>
</body>
</html>
"""


def main() -> None:
    if not ANALYTICS_JSON.exists():
        raise FileNotFoundError(f"Missing {ANALYTICS_JSON}. Run python/run_pipeline.py first.")
    data = json.loads(ANALYTICS_JSON.read_text(encoding="utf-8"))
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    md_path = REPORTS_DIR / "weekly_digest.md"
    html_path = REPORTS_DIR / "weekly_digest.html"
    md_path.write_text(build_markdown(data), encoding="utf-8")
    html_path.write_text(build_html(data), encoding="utf-8")
    print(f"Generated weekly executive digests:")
    print(f"  Markdown: {md_path}")
    print(f"  HTML:     {html_path}")


if __name__ == "__main__":
    main()
