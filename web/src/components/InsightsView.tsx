import { useMemo, useState } from 'react';
import { ArrowRight, RotateCcw } from 'lucide-react';
import type { Experiment, Recommendation } from '../types/analytics';

interface InsightsViewProps {
  recommendations: Recommendation[];
  experiments: Experiment[];
}

const TONE_CLS = {
  positive: 'border-emerald-200 bg-emerald-50 text-emerald-800',
  warning: 'border-amber-200 bg-amber-50 text-amber-800',
  neutral: 'border-slate-200 bg-slate-100 text-slate-700',
  negative: 'border-red-200 bg-red-50 text-red-800',
};

export function InsightsView({ recommendations, experiments }: InsightsViewProps) {
  const initialAlloc = useMemo(
    () => Object.fromEntries(experiments.map((e) => [e.campaign_id, e.budget_usd])),
    [experiments]
  );
  const [alloc, setAlloc] = useState<Record<string, number>>(initialAlloc);

  const baselineRev = useMemo(
    () => experiments.reduce((sum, e) => sum + e.financials.total_net_rev_usd, 0),
    [experiments]
  );
  const baselineBudget = useMemo(
    () => experiments.reduce((sum, e) => sum + e.budget_usd, 0),
    [experiments]
  );

  const simRev = useMemo(() => {
    return experiments.reduce((sum, e) => {
      const ratio = (alloc[e.campaign_id] ?? e.budget_usd) / Math.max(1, e.budget_usd);
      // Mild diminishing returns elasticity (0.82)
      const factor = Math.pow(ratio, 0.82);
      return sum + e.financials.total_net_rev_usd * factor;
    }, 0);
  }, [alloc, experiments]);

  const simBudget = useMemo(() => Object.values(alloc).reduce((a, b) => a + b, 0), [alloc]);

  const applyRecommended = () => {
    const next: Record<string, number> = {};
    recommendations.forEach((r) => {
      const base = initialAlloc[r.campaign_id] ?? 0;
      next[r.campaign_id] = Math.round(base * (1 + r.suggested_budget_change_pct / 100));
    });
    setAlloc(next);
  };

  return (
    <div className="space-y-5">
      {/* Interactive Budget Reallocation Simulator */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 pb-4">
          <div>
            <h3 className="text-sm font-semibold text-slate-900">Budget Reallocation Simulator</h3>
            <p className="text-xs text-slate-500">
              Models 28-day net revenue under diminishing returns (elasticity = 0.82) when shifting spend between campaigns
            </p>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={applyRecommended}
              className="rounded-lg bg-[#003087] px-3 py-1.5 text-xs font-medium text-white transition hover:bg-[#00256b]"
            >
              Apply Recommended Split
            </button>
            <button
              onClick={() => setAlloc(initialAlloc)}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-50"
            >
              <RotateCcw className="h-3 w-3" /> Reset
            </button>
          </div>
        </div>

        <div className="mt-4 grid grid-cols-1 gap-6 lg:grid-cols-3">
          <div className="space-y-3.5 lg:col-span-2">
            {experiments.map((e) => {
              const val = alloc[e.campaign_id] ?? e.budget_usd;
              const deltaPct = ((val - e.budget_usd) / e.budget_usd) * 100;
              return (
                <div key={e.campaign_id} className="space-y-1">
                  <div className="flex items-center justify-between text-xs">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-[10px] text-slate-400">{e.campaign_id}</span>
                      <span className="font-medium text-slate-800">{e.short_name}</span>
                      <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-medium text-slate-600">
                        ROAS {e.financials.roas.toFixed(2)}×
                      </span>
                    </div>
                    <div className="font-mono text-xs font-semibold tabular text-slate-900">
                      ${val.toLocaleString()}
                      <span
                        className={`ml-1.5 text-[10px] ${
                          deltaPct > 0.5 ? 'text-emerald-700' : deltaPct < -0.5 ? 'text-red-700' : 'text-slate-400'
                        }`}
                      >
                        ({deltaPct >= 0 ? '+' : ''}
                        {deltaPct.toFixed(0)}%)
                      </span>
                    </div>
                  </div>
                  <input
                    type="range"
                    min={Math.round(e.budget_usd * 0.25)}
                    max={Math.round(e.budget_usd * 1.75)}
                    step={500}
                    value={val}
                    onChange={(ev) => setAlloc((prev) => ({ ...prev, [e.campaign_id]: Number(ev.target.value) }))}
                    className="studio-slider w-full"
                  />
                </div>
              );
            })}
          </div>

          <div className="flex flex-col justify-center rounded-xl border border-slate-100 bg-slate-50/90 p-5">
            <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
              Projected 28-Day Impact
            </div>
            <div className="mt-2 font-mono text-3xl font-semibold tabular text-slate-900">
              ${(simRev / 1000).toFixed(1)}k
            </div>
            <div className="mt-1 font-mono text-xs tabular">
              <span className={simRev >= baselineRev ? 'text-emerald-700' : 'text-red-700'}>
                {simRev >= baselineRev ? '+' : ''}${((simRev - baselineRev) / 1000).toFixed(1)}k vs. baseline
              </span>
            </div>
            <div className="mt-4 space-y-1.5 border-t border-slate-200 pt-3 text-xs">
              <div className="flex justify-between">
                <span className="text-slate-500">Simulated Budget</span>
                <span className="font-mono font-medium tabular">${simBudget.toLocaleString()}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Baseline Budget</span>
                <span className="font-mono font-medium tabular">${baselineBudget.toLocaleString()}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Annualized Delta</span>
                <span className={`font-mono font-semibold tabular ${simRev >= baselineRev ? 'text-emerald-700' : 'text-red-700'}`}>
                  {simRev >= baselineRev ? '+' : ''}${(((simRev - baselineRev) * 365) / 28 / 1000).toFixed(0)}k / yr
                </span>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Recommendation Cards */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        {recommendations.map((rec) => (
          <div key={rec.campaign_id} className="flex flex-col rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="flex items-start justify-between gap-3">
              <div>
                <div className="flex items-center gap-2 text-xs text-slate-500">
                  <span className="font-mono font-semibold text-[#003087]">{rec.campaign_id}</span>
                  <span>·</span>
                  <span>{rec.channel}</span>
                </div>
                <h4 className="mt-1 text-sm font-semibold text-slate-900">{rec.headline}</h4>
              </div>
              <span className={`shrink-0 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${TONE_CLS[rec.tone]}`}>
                {rec.decision}
              </span>
            </div>

            <p className="mt-2.5 text-xs leading-relaxed text-slate-600">{rec.rationale}</p>

            <ul className="mt-3 space-y-1.5 border-t border-slate-100 pt-3">
              {rec.action_items.map((item, idx) => (
                <li key={idx} className="flex items-start gap-2 text-xs text-slate-700">
                  <ArrowRight className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#0070BA]" />
                  <span>{item}</span>
                </li>
              ))}
            </ul>

            {rec.projected_annual_impact_usd > 0 && (
              <div className="mt-4 flex items-center justify-between rounded-lg bg-slate-50 px-3 py-2 text-xs">
                <span className="text-slate-500">{rec.impact_label}</span>
                <span className="font-mono font-semibold tabular text-emerald-700">
                  ${rec.projected_annual_impact_usd.toLocaleString()} / yr
                </span>
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
