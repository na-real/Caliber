import { AlertTriangle, CheckCircle2, Clock, XCircle } from 'lucide-react';
import type { Experiment } from '../types/analytics';

interface ExperimentViewProps {
  experiments: Experiment[];
  selected: Experiment;
  onSelect: (id: string) => void;
}

const BADGE_MAP = {
  SHIP: { cls: 'bg-emerald-50 text-emerald-800 border-emerald-200', icon: CheckCircle2 },
  HOLD: { cls: 'bg-amber-50 text-amber-800 border-amber-200', icon: AlertTriangle },
  EXTEND: { cls: 'bg-slate-100 text-slate-700 border-slate-200', icon: Clock },
  KILL: { cls: 'bg-red-50 text-red-800 border-red-200', icon: XCircle },
};

function ForestPlot({ experiments, selectedId, onSelect }: { experiments: Experiment[]; selectedId: string; onSelect: (id: string) => void }) {
  const minX = -25;
  const maxX = 35;
  const toPct = (v: number) => ((v - minX) / (maxX - minX)) * 100;

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="mb-3 flex items-baseline justify-between">
        <div>
          <h3 className="text-sm font-semibold text-slate-900">Relative Lift Forest Plot (95% CI)</h3>
          <p className="text-xs text-slate-500">Intervals crossing 0% are statistically inconclusive at α = 0.05</p>
        </div>
        <span className="font-mono text-[10px] text-slate-400">Delta Method · BH-FDR</span>
      </div>

      <div className="relative space-y-2.5 pt-2">
        {/* Zero reference line */}
        <div
          className="pointer-events-none absolute bottom-5 top-0 z-0 border-l border-dashed border-slate-400"
          style={{ left: `calc(140px + (100% - 140px) * ${toPct(0) / 100})` }}
        />

        {experiments.map((e) => {
          const left = Math.max(0, Math.min(100, toPct(e.conversion.ci_rel_low_pct)));
          const right = Math.max(0, Math.min(100, toPct(e.conversion.ci_rel_high_pct)));
          const mid = Math.max(0, Math.min(100, toPct(e.conversion.rel_lift_pct)));
          const dotColor =
            e.decision === 'SHIP'
              ? 'bg-emerald-600'
              : e.decision === 'HOLD'
              ? 'bg-amber-600'
              : e.decision === 'KILL'
              ? 'bg-red-600'
              : 'bg-slate-600';
          const isSel = e.campaign_id === selectedId;

          return (
            <button
              key={e.campaign_id}
              onClick={() => onSelect(e.campaign_id)}
              className={`flex w-full items-center gap-3 rounded-lg px-2 py-1.5 text-left transition ${
                isSel ? 'bg-slate-100/90 ring-1 ring-slate-200' : 'hover:bg-slate-50'
              }`}
            >
              <div className="w-[128px] shrink-0">
                <div className="truncate text-xs font-semibold text-slate-900">{e.short_name}</div>
                <div className="font-mono text-[10px] text-slate-500">
                  {e.conversion.rel_lift_pct >= 0 ? '+' : ''}
                  {e.conversion.rel_lift_pct.toFixed(1)}% · q={e.conversion.fdr_q_value < 0.001 ? '<.001' : e.conversion.fdr_q_value.toFixed(3)}
                </div>
              </div>
              <div className="relative h-6 flex-1">
                <div
                  className="absolute top-1/2 h-[2px] -translate-y-1/2 bg-slate-400"
                  style={{ left: `${left}%`, width: `${Math.max(1, right - left)}%` }}
                />
                <div className="absolute top-1/2 h-2.5 w-[2px] -translate-y-1/2 bg-slate-500" style={{ left: `${left}%` }} />
                <div className="absolute top-1/2 h-2.5 w-[2px] -translate-y-1/2 bg-slate-500" style={{ left: `${right}%` }} />
                <div
                  className={`absolute top-1/2 h-3 w-3 -translate-x-1/2 -translate-y-1/2 rounded-full ring-2 ring-white ${dotColor}`}
                  style={{ left: `${mid}%` }}
                />
              </div>
            </button>
          );
        })}

        {/* Axis labels */}
        <div className="flex justify-between pl-[140px] pt-1 font-mono text-[10px] text-slate-400">
          {[-20, -10, 0, 10, 20, 30].map((v) => (
            <span key={v}>{v > 0 ? `+${v}%` : `${v}%`}</span>
          ))}
        </div>
      </div>
    </div>
  );
}

function TrajectoryChart({ exp }: { exp: Experiment }) {
  const pts = exp.trajectory;
  const W = 560;
  const H = 175;
  const padL = 38;
  const padR = 14;
  const padT = 14;
  const padB = 26;

  const allVals = pts.flatMap((p) => [p.ctrl_cum_cvr, p.treat_cum_cvr]);
  const minY = Math.max(0, Math.min(...allVals) - 0.8);
  const maxY = Math.max(...allVals) + 0.8;
  const x = (i: number) => padL + (i / Math.max(1, pts.length - 1)) * (W - padL - padR);
  const y = (v: number) => padT + (1 - (v - minY) / Math.max(0.1, maxY - minY)) * (H - padT - padB);

  const ctrlPath = pts.map((p, i) => `${i === 0 ? 'M' : 'L'}${x(i).toFixed(1)},${y(p.ctrl_cum_cvr).toFixed(1)}`).join(' ');
  const treatPath = pts.map((p, i) => `${i === 0 ? 'M' : 'L'}${x(i).toFixed(1)},${y(p.treat_cum_cvr).toFixed(1)}`).join(' ');

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="mb-2 flex items-baseline justify-between">
        <div>
          <h3 className="text-sm font-semibold text-slate-900">28-Day Cumulative Conversion Trajectory</h3>
          <p className="text-xs text-slate-500">Illustrates stabilization vs. early peeking noise</p>
        </div>
        <div className="flex items-center gap-3 text-[11px] text-slate-500">
          <span className="inline-flex items-center gap-1">
            <span className="h-0.5 w-3 bg-slate-400" /> Control
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-0.5 w-3 bg-[#003087]" /> Treatment
          </span>
        </div>
      </div>

      <svg viewBox={`0 0 ${W} ${H}`} className="w-full overflow-visible">
        {[0, 0.25, 0.5, 0.75, 1].map((t) => {
          const val = minY + t * (maxY - minY);
          const yy = y(val);
          return (
            <g key={t}>
              <line x1={padL} y1={yy} x2={W - padR} y2={yy} stroke="#e2e8f0" strokeWidth="1" />
              <text x={padL - 6} y={yy + 3} textAnchor="end" className="fill-slate-400 font-mono text-[9px]">
                {val.toFixed(1)}%
              </text>
            </g>
          );
        })}
        <path d={ctrlPath} fill="none" stroke="#94a3b8" strokeWidth="2" strokeDasharray="4 3" />
        <path d={treatPath} fill="none" stroke="#003087" strokeWidth="2.2" />
        <text x={padL} y={H - 6} className="fill-slate-400 font-mono text-[9px]">
          {pts[0]?.date}
        </text>
        <text x={W - padR} y={H - 6} textAnchor="end" className="fill-slate-400 font-mono text-[9px]">
          {pts[pts.length - 1]?.date}
        </text>
      </svg>
    </div>
  );
}

export function ExperimentView({ experiments, selected, onSelect }: ExperimentViewProps) {
  const BadgeIcon = BADGE_MAP[selected.decision].icon;

  return (
    <div className="space-y-4">
      {/* Selector pills */}
      <div className="flex flex-wrap gap-2">
        {experiments.map((e) => {
          const active = e.campaign_id === selected.campaign_id;
          return (
            <button
              key={e.campaign_id}
              onClick={() => onSelect(e.campaign_id)}
              className={`inline-flex items-center gap-2 rounded-lg border px-3 py-1.5 text-xs font-medium transition ${
                active
                  ? 'border-[#003087] bg-[#003087] text-white shadow-sm'
                  : 'border-slate-200 bg-white text-slate-700 hover:border-slate-300'
              }`}
            >
              <span className="font-mono text-[10px] opacity-80">{e.campaign_id}</span>
              <span>{e.short_name}</span>
            </button>
          );
        })}
      </div>

      {/* Selected Experiment Detail Card */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-start justify-between gap-4 border-b border-slate-100 pb-4">
          <div className="max-w-3xl">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-mono text-xs font-semibold text-[#003087]">{selected.campaign_id}</span>
              <span className="text-xs text-slate-400">·</span>
              <span className="text-xs font-medium text-slate-500">{selected.channel}</span>
              <span className="text-xs text-slate-400">·</span>
              <span className="text-xs text-slate-500">{selected.start_date} → {selected.end_date}</span>
            </div>
            <h2 className="mt-1 text-lg font-semibold text-slate-900">{selected.name}</h2>
            <p className="mt-1 text-xs leading-relaxed text-slate-600">{selected.hypothesis}</p>
          </div>
          <span
            className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-semibold ${BADGE_MAP[selected.decision].cls}`}
          >
            <BadgeIcon className="h-3.5 w-3.5" />
            {selected.decision}
          </span>
        </div>

        {/* SRM Warning Banner */}
        {selected.srm.flagged && (
          <div className="mt-4 flex items-start gap-3 rounded-lg border border-amber-200 bg-amber-50 p-3.5 text-xs text-amber-900">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
            <div>
              <div className="font-semibold">Sample Ratio Mismatch (SRM) Flagged</div>
              <p className="mt-0.5 text-amber-800">
                Expected 50.0% / 50.0% split, observed {(selected.srm.observed_treat_share * 100).toFixed(1)}% treatment vs.{' '}
                {((1 - selected.srm.observed_treat_share) * 100).toFixed(1)}% control (χ² = {selected.srm.chi2_stat.toFixed(2)}, p ={' '}
                {selected.srm.p_value.toExponential(2)}). Do not trust aggregate p-values until randomization logging is fixed.
              </p>
            </div>
          </div>
        )}

        {/* Stats Grid */}
        <div className="mt-4 grid grid-cols-2 gap-3 md:grid-cols-3 lg:grid-cols-6">
          {[
            {
              k: 'Control CVR',
              v: `${selected.conversion.ctrl_cvr_pct.toFixed(2)}%`,
              s: `n = ${selected.sample.ctrl_exposed.toLocaleString()}`,
            },
            {
              k: 'Treatment CVR',
              v: `${selected.conversion.treat_cvr_pct.toFixed(2)}%`,
              s: `n = ${selected.sample.treat_exposed.toLocaleString()}`,
            },
            {
              k: 'Relative Lift',
              v: `${selected.conversion.rel_lift_pct >= 0 ? '+' : ''}${selected.conversion.rel_lift_pct.toFixed(2)}%`,
              s: `[${selected.conversion.ci_rel_low_pct.toFixed(1)}%, ${selected.conversion.ci_rel_high_pct.toFixed(1)}%]`,
              tone: selected.conversion.rel_lift_pct >= 0 ? 'text-emerald-700' : 'text-red-700',
            },
            {
              k: 'p-value / FDR q',
              v: selected.conversion.p_value < 0.0001 ? '< 0.0001' : selected.conversion.p_value.toFixed(4),
              s: `q = ${selected.conversion.fdr_q_value < 0.0001 ? '< 0.0001' : selected.conversion.fdr_q_value.toFixed(4)}`,
            },
            {
              k: 'Power (80% MDE)',
              v: `${selected.power.achieved_power_pct.toFixed(1)}%`,
              s: `MDE ±${selected.power.mde_rel_80pct.toFixed(1)}%`,
            },
            {
              k: 'AOV / Net Lift',
              v: `$${selected.aov.treat_usd.toFixed(0)}`,
              s: `${selected.aov.rel_lift_pct >= 0 ? '+' : ''}${selected.aov.rel_lift_pct.toFixed(1)}% AOV`,
            },
          ].map((stat) => (
            <div key={stat.k} className="rounded-lg border border-slate-100 bg-slate-50/70 p-3">
              <div className="text-[10px] font-medium uppercase tracking-wider text-slate-500">{stat.k}</div>
              <div className={`mt-1 font-mono text-base font-semibold tabular ${stat.tone ?? 'text-slate-900'}`}>
                {stat.v}
              </div>
              <div className="font-mono text-[10px] text-slate-500">{stat.s}</div>
            </div>
          ))}
        </div>
      </div>

      {/* Charts */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <ForestPlot experiments={experiments} selectedId={selected.campaign_id} onSelect={onSelect} />
        <TrajectoryChart exp={selected} />
      </div>
    </div>
  );
}
