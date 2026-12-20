import { AlertTriangle } from 'lucide-react';
import type { Experiment } from '../types/analytics';

interface SegmentsViewProps {
  experiments: Experiment[];
  selected: Experiment;
  onSelect: (id: string) => void;
}

function liftColor(lift: number): string {
  if (lift >= 12) return 'bg-emerald-600 text-white';
  if (lift >= 5) return 'bg-emerald-100 text-emerald-900';
  if (lift >= 0) return 'bg-slate-100 text-slate-700';
  if (lift > -6) return 'bg-amber-100 text-amber-900';
  return 'bg-red-100 text-red-900';
}

export function SegmentsView({ experiments, selected, onSelect }: SegmentsViewProps) {
  const regions = ['North America', 'Europe', 'APAC', 'LATAM'];
  const devices = ['Mobile App', 'Mobile Web', 'Desktop'];

  const cellMap = new Map(selected.segments.map((s) => [`${s.region}|${s.device_type}`, s]));

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap gap-2">
          {experiments.map((e) => (
            <button
              key={e.campaign_id}
              onClick={() => onSelect(e.campaign_id)}
              className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition ${
                e.campaign_id === selected.campaign_id
                  ? 'border-[#003087] bg-[#003087] text-white'
                  : 'border-slate-200 bg-white text-slate-700 hover:border-slate-300'
              }`}
            >
              {e.campaign_id} · {e.short_name}
            </button>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        {/* Region x Device Heatmap */}
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-2">
          <div className="mb-4">
            <h3 className="text-sm font-semibold text-slate-900">
              Segment Lift Heatmap — {selected.short_name}
            </h3>
            <p className="text-xs text-slate-500">Relative conversion lift across Region × Device cohorts</p>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full border-separate border-spacing-1.5 text-xs">
              <thead>
                <tr>
                  <th className="p-2 text-left text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                    Region
                  </th>
                  {devices.map((d) => (
                    <th key={d} className="p-2 text-center text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                      {d}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {regions.map((r) => (
                  <tr key={r}>
                    <td className="whitespace-nowrap px-2 py-2 font-medium text-slate-700">{r}</td>
                    {devices.map((d) => {
                      const c = cellMap.get(`${r}|${d}`);
                      if (!c) return <td key={d} className="rounded-lg bg-slate-50 p-3 text-center">—</td>;
                      return (
                        <td key={d} className={`rounded-lg p-3 text-center transition ${liftColor(c.rel_lift_pct)}`}>
                          <div className="font-mono text-sm font-semibold tabular">
                            {c.rel_lift_pct >= 0 ? '+' : ''}
                            {c.rel_lift_pct.toFixed(1)}%
                          </div>
                          <div className="mt-0.5 font-mono text-[10px] opacity-80">
                            {c.ctrl_cvr_pct.toFixed(1)}% → {c.treat_cvr_pct.toFixed(1)}%
                          </div>
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        {/* Simpson's Paradox Diagnostic Panel */}
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex items-start justify-between gap-2">
            <div>
              <h3 className="text-sm font-semibold text-slate-900">Customer Tier Diagnostic</h3>
              <p className="text-xs text-slate-500">Checks for Simpson&apos;s Paradox &amp; traffic skew</p>
            </div>
            {selected.simpsons_paradox.detected && (
              <span className="inline-flex items-center gap-1 rounded-full bg-amber-100 px-2 py-0.5 text-[10px] font-semibold text-amber-800">
                <AlertTriangle className="h-3 w-3" /> Paradox
              </span>
            )}
          </div>

          {selected.simpsons_paradox.detected && (
            <div className="mt-3 rounded-lg border border-amber-200 bg-amber-50 p-3 text-[11px] leading-relaxed text-amber-900">
              Aggregate lift appears{' '}
              <strong className="font-mono">
                {selected.conversion.rel_lift_pct >= 0 ? '+' : ''}
                {selected.conversion.rel_lift_pct.toFixed(2)}%
              </strong>
              , yet <strong>every tier reverses sign</strong> due to treatment over-indexing on Power Users!
            </div>
          )}

          <div className="mt-4 space-y-2.5">
            {selected.simpsons_paradox.tiers.map((t) => (
              <div key={t.tier} className="rounded-lg border border-slate-100 bg-slate-50/80 p-3">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-semibold text-slate-800">{t.tier}</span>
                  <span
                    className={`font-mono font-semibold tabular ${
                      t.rel_lift_pct >= 0 ? 'text-emerald-700' : 'text-red-700'
                    }`}
                  >
                    {t.rel_lift_pct >= 0 ? '+' : ''}
                    {t.rel_lift_pct.toFixed(2)}%
                  </span>
                </div>
                <div className="mt-1 flex items-center justify-between font-mono text-[10px] text-slate-500">
                  <span>Split: {t.treat_share_pct.toFixed(1)}% T</span>
                  <span>
                    {t.ctrl_cvr_pct.toFixed(2)}% → {t.treat_cvr_pct.toFixed(2)}%
                  </span>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
