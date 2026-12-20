import { AlertTriangle, CheckCircle2, CreditCard, RefreshCw } from 'lucide-react';
import type { PaymentsPayload } from '../types/analytics';

interface PaymentsViewProps {
  payments: PaymentsPayload;
}

function fmtUsd(value: number): string {
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: 'USD',
    maximumFractionDigits: 0,
  }).format(value);
}

function num(v: string | number | null | undefined): number {
  return typeof v === 'number' ? v : Number(v ?? 0);
}

export function PaymentsView({ payments }: PaymentsViewProps) {
  const { kpis, methods, failure_reasons, daily_gmv, rfm_segments, device_failure_matrix } = payments;

  const maxFailCount = Math.max(1, ...failure_reasons.map((f) => num(f.failure_count)));
  const maxRfmGmv = Math.max(1, ...rfm_segments.map((r) => num(r.total_gmv_usd)));

  // Daily GMV + 7-day rolling average SVG coordinates
  const chartW = 760;
  const chartH = 190;
  const padL = 56;
  const padR = 16;
  const padT = 14;
  const padB = 28;
  const plotW = chartW - padL - padR;
  const plotH = chartH - padT - padB;
  const gmvValues = daily_gmv.map((d) => num(d.daily_gmv_usd));
  const rollValues = daily_gmv.map((d) => num(d.rolling_7d_avg_gmv_usd));
  const maxGmv = Math.max(1, ...gmvValues, ...rollValues) * 1.1;
  const xAt = (i: number) => padL + (daily_gmv.length > 1 ? (i / (daily_gmv.length - 1)) * plotW : plotW / 2);
  const yAt = (v: number) => padT + plotH - (v / maxGmv) * plotH;
  const rollPath = rollValues.map((v, i) => `${i === 0 ? 'M' : 'L'}${xAt(i).toFixed(1)},${yAt(v).toFixed(1)}`).join(' ');
  const barW = Math.max(6, Math.min(18, plotW / Math.max(1, daily_gmv.length) - 4));

  return (
    <div className="space-y-5">
      {/* Payment KPI Cards */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-slate-200 bg-white p-4">
          <div className="flex items-center justify-between text-[11px] font-medium uppercase tracking-wide text-slate-500">
            <span>Succeeded GMV</span>
            <CreditCard className="h-3.5 w-3.5 text-[#0070BA]" />
          </div>
          <div className="mt-1.5 font-mono text-2xl font-bold text-slate-900">
            {fmtUsd(kpis.succeeded_gmv_usd)}
          </div>
          <p className="mt-1 text-xs text-slate-500">
            {kpis.succeeded_txns.toLocaleString()} settled · Fees {fmtUsd(kpis.total_fees_usd)}
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4">
          <div className="flex items-center justify-between text-[11px] font-medium uppercase tracking-wide text-slate-500">
            <span>Auth Success Rate</span>
            <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
          </div>
          <div className="mt-1.5 font-mono text-2xl font-bold text-emerald-700">
            {kpis.success_rate_pct.toFixed(2)}%
          </div>
          <p className="mt-1 text-xs text-slate-500">
            {kpis.total_attempts.toLocaleString()} total payment attempts
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4">
          <div className="flex items-center justify-between text-[11px] font-medium uppercase tracking-wide text-slate-500">
            <span>Failure / Decline Rate</span>
            <AlertTriangle className="h-3.5 w-3.5 text-rose-600" />
          </div>
          <div className="mt-1.5 font-mono text-2xl font-bold text-rose-700">
            {kpis.failure_rate_pct.toFixed(2)}%
          </div>
          <p className="mt-1 text-xs text-slate-500">
            {kpis.failed_txns.toLocaleString()} failed/declined · Refund {kpis.refund_rate_pct.toFixed(2)}%
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4">
          <div className="flex items-center justify-between text-[11px] font-medium uppercase tracking-wide text-slate-500">
            <span>Retry Recovery GMV</span>
            <RefreshCw className="h-3.5 w-3.5 text-[#003087]" />
          </div>
          <div className="mt-1.5 font-mono text-2xl font-bold text-[#003087]">
            {fmtUsd(kpis.recovered_gmv_usd)}
          </div>
          <p className="mt-1 text-xs text-slate-500">
            {kpis.retry_recovery_rate_pct.toFixed(1)}% recovery ({kpis.retry_recovered_txns.toLocaleString()} / {kpis.retry_attempts.toLocaleString()} retries)
          </p>
        </div>
      </div>

      {/* Payment Method Performance Table */}
      <div className="rounded-xl border border-slate-200 bg-white p-4">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">Payment Method Reliability &amp; Economics</h2>
            <p className="text-xs text-slate-500">
              Live SQL rollup from <code className="rounded bg-slate-100 px-1 py-0.5 font-mono text-[11px]">sql/07_payment_method_performance.sql</code>
            </p>
          </div>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 text-[11px] uppercase tracking-wide text-slate-500">
                <th className="py-2 pr-3">Method</th>
                <th className="py-2 px-3 text-right">Attempts</th>
                <th className="py-2 px-3">Success Rate</th>
                <th className="py-2 px-3 text-right">Failure %</th>
                <th className="py-2 px-3 text-right">Refund %</th>
                <th className="py-2 px-3 text-right">Succeeded GMV</th>
                <th className="py-2 pl-3 text-right">Avg Ticket</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {methods.map((m) => {
                const succ = num(m.success_rate_pct);
                return (
                  <tr key={String(m.payment_method)} className="hover:bg-slate-50/70">
                    <td className="py-2.5 pr-3 font-medium text-slate-900">{String(m.payment_method)}</td>
                    <td className="py-2.5 px-3 text-right font-mono text-slate-700">
                      {num(m.total_attempts).toLocaleString()}
                    </td>
                    <td className="py-2.5 px-3">
                      <div className="flex items-center gap-2">
                        <div className="h-2 w-24 overflow-hidden rounded-full bg-slate-100">
                          <div
                            className="h-full rounded-full bg-emerald-500"
                            style={{ width: `${Math.min(100, succ)}%` }}
                          />
                        </div>
                        <span className="font-mono font-medium text-slate-800">{succ.toFixed(2)}%</span>
                      </div>
                    </td>
                    <td className="py-2.5 px-3 text-right font-mono text-rose-700">{num(m.failure_rate_pct).toFixed(2)}%</td>
                    <td className="py-2.5 px-3 text-right font-mono text-amber-700">{num(m.refund_rate_pct).toFixed(2)}%</td>
                    <td className="py-2.5 px-3 text-right font-mono font-medium text-slate-900">{fmtUsd(num(m.succeeded_gmv_usd))}</td>
                    <td className="py-2.5 pl-3 text-right font-mono text-slate-700">${num(m.avg_ticket_usd).toFixed(2)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      {/* Daily GMV & 7-Day Rolling Moving Average */}
      <div className="rounded-xl border border-slate-200 bg-white p-4">
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">Daily Succeeded GMV &amp; 7-Day Rolling Average</h2>
            <p className="text-xs text-slate-500">
              Computed with SQL window frame <code className="rounded bg-slate-100 px-1 py-0.5 font-mono text-[11px]">ROWS BETWEEN 6 PRECEDING AND CURRENT ROW</code>
            </p>
          </div>
          <div className="flex items-center gap-3 text-[11px] text-slate-500">
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-sm bg-[#0070BA]/30" /> Daily GMV
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-0.5 w-4 bg-[#003087]" /> 7-Day Avg
            </span>
          </div>
        </div>
        <div className="overflow-x-auto">
          <svg viewBox={`0 0 ${chartW} ${chartH}`} className="h-48 w-full min-w-[600px]">
            {[0.25, 0.5, 0.75, 1].map((frac) => {
              const val = maxGmv * frac;
              const y = yAt(val);
              return (
                <g key={frac}>
                  <line x1={padL} x2={chartW - padR} y1={y} y2={y} stroke="#E2E8F0" strokeDasharray="3 3" />
                  <text x={padL - 8} y={y + 4} textAnchor="end" className="fill-slate-400 font-mono text-[10px]">
                    ${Math.round(val / 1000)}k
                  </text>
                </g>
              );
            })}
            {daily_gmv.map((d, i) => {
              const x = xAt(i);
              const h = plotH - (yAt(num(d.daily_gmv_usd)) - padT);
              return (
                <g key={String(d.transaction_date)}>
                  <rect
                    x={x - barW / 2}
                    y={yAt(num(d.daily_gmv_usd))}
                    width={barW}
                    height={Math.max(1, h)}
                    rx={2}
                    fill="#0070BA"
                    fillOpacity={0.28}
                  >
                    <title>
                      {String(d.transaction_date)}: {fmtUsd(num(d.daily_gmv_usd))} (7d avg {fmtUsd(num(d.rolling_7d_avg_gmv_usd))})
                    </title>
                  </rect>
                  {(i === 0 || i === Math.floor(daily_gmv.length / 2) || i === daily_gmv.length - 1 || i % 7 === 0) && (
                    <text x={x} y={chartH - 8} textAnchor="middle" className="fill-slate-400 font-mono text-[10px]">
                      {String(d.transaction_date).slice(5)}
                    </text>
                  )}
                </g>
              );
            })}
            <path d={rollPath} fill="none" stroke="#003087" strokeWidth={2.2} />
          </svg>
        </div>
      </div>

      {/* Failure Reasons & RFM Segments */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-4">
          <h2 className="text-sm font-semibold text-slate-900">Top Payment Failure &amp; Decline Reasons</h2>
          <p className="mb-3 text-xs text-slate-500">Ranked by attempt volume and GMV at risk</p>
          <div className="space-y-2.5">
            {failure_reasons.slice(0, 8).map((f) => {
              const cnt = num(f.failure_count);
              const pct = (cnt / maxFailCount) * 100;
              return (
                <div key={`${f.failure_reason}-${f.transaction_status}`}>
                  <div className="mb-1 flex items-center justify-between text-xs">
                    <span className="font-medium text-slate-800">
                      {String(f.failure_reason)}{' '}
                      <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] text-slate-500">
                        {String(f.transaction_status)}
                      </span>
                    </span>
                    <span className="font-mono text-[11px] text-slate-600">
                      {cnt.toLocaleString()} ({num(f.share_of_failures_pct).toFixed(1)}%) · {fmtUsd(num(f.attempted_gmv_at_risk_usd))}
                    </span>
                  </div>
                  <div className="h-2 overflow-hidden rounded-full bg-slate-100">
                    <div
                      className={`h-full rounded-full ${f.transaction_status === 'declined' ? 'bg-rose-500' : 'bg-amber-500'}`}
                      style={{ width: `${pct}%` }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4">
          <h2 className="text-sm font-semibold text-slate-900">Customer RFM Segmentation (NTILE 4)</h2>
          <p className="mb-3 text-xs text-slate-500">Recency, Frequency &amp; Monetary wallet tiers from succeeded payments</p>
          <div className="space-y-2.5">
            {rfm_segments.map((r) => {
              const gmv = num(r.total_gmv_usd);
              const pct = (gmv / maxRfmGmv) * 100;
              return (
                <div key={String(r.rfm_segment)}>
                  <div className="mb-1 flex items-center justify-between text-xs">
                    <span className="font-medium text-slate-800">{String(r.rfm_segment)}</span>
                    <span className="font-mono text-[11px] text-slate-600">
                      {num(r.customers).toLocaleString()} ({num(r.share_pct).toFixed(1)}%) · {fmtUsd(gmv)}
                    </span>
                  </div>
                  <div className="h-2 overflow-hidden rounded-full bg-slate-100">
                    <div className="h-full rounded-full bg-[#0070BA]" style={{ width: `${pct}%` }} />
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {/* Device x Method Failure Matrix */}
      <div className="rounded-xl border border-slate-200 bg-white p-4">
        <h2 className="text-sm font-semibold text-slate-900">Device × Payment Method Failure Matrix</h2>
        <p className="mb-3 text-xs text-slate-500">Pinpoints mobile vs. desktop authorization friction hotspots</p>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 text-[11px] uppercase tracking-wide text-slate-500">
                <th className="py-2 pr-3">Device</th>
                <th className="py-2 px-3">Payment Method</th>
                <th className="py-2 px-3 text-right">Attempts</th>
                <th className="py-2 px-3 text-right">Succeeded</th>
                <th className="py-2 px-3 text-right">Failed / Declined</th>
                <th className="py-2 px-3 text-right">Failure Rate</th>
                <th className="py-2 pl-3 text-right">Avg Ticket</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {device_failure_matrix.map((row) => {
                const fr = num(row.failure_rate_pct);
                const badgeClass =
                  fr >= 26
                    ? 'bg-rose-50 text-rose-700 border-rose-200'
                    : fr >= 21
                      ? 'bg-amber-50 text-amber-700 border-amber-200'
                      : 'bg-emerald-50 text-emerald-700 border-emerald-200';
                return (
                  <tr key={`${row.device_type}-${row.payment_method}`} className="hover:bg-slate-50/70">
                    <td className="py-2 pr-3 font-medium text-slate-800">{String(row.device_type)}</td>
                    <td className="py-2 px-3 text-slate-700">{String(row.payment_method)}</td>
                    <td className="py-2 px-3 text-right font-mono text-slate-600">{num(row.total_attempts).toLocaleString()}</td>
                    <td className="py-2 px-3 text-right font-mono text-slate-600">{num(row.succeeded_txns).toLocaleString()}</td>
                    <td className="py-2 px-3 text-right font-mono text-slate-600">{num(row.failed_txns).toLocaleString()}</td>
                    <td className="py-2 px-3 text-right">
                      <span className={`inline-block rounded-md border px-1.5 py-0.5 font-mono text-[11px] font-medium ${badgeClass}`}>
                        {fr.toFixed(2)}%
                      </span>
                    </td>
                    <td className="py-2 pl-3 text-right font-mono text-slate-700">${num(row.avg_ticket_usd).toFixed(2)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
