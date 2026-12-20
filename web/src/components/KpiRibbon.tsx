import type { AnalyticsPayload } from '../types/analytics';

interface KpiRibbonProps {
  overview: AnalyticsPayload['overview'];
}

export function KpiRibbon({ overview }: KpiRibbonProps) {
  const cards = [
    {
      label: 'Exposed Users',
      value: overview.total_exposed.toLocaleString(),
      sub: `${overview.total_conversions.toLocaleString()} conversions`,
    },
    {
      label: 'Blended CVR',
      value: `${overview.blended_cvr_pct.toFixed(2)}%`,
      sub: 'Across 5 active tests',
    },
    {
      label: 'Net Revenue',
      value: `$${(overview.total_net_rev_usd / 1000).toFixed(1)}k`,
      sub: `$${(overview.total_spend_usd / 1000).toFixed(1)}k total spend`,
    },
    {
      label: 'Blended ROAS',
      value: `${overview.blended_roas.toFixed(2)}×`,
      sub: 'Net revenue / cost',
    },
    {
      label: 'Annual Lift Potential',
      value: `$${(overview.projected_annual_lift_usd / 1000).toFixed(0)}k`,
      sub: `${overview.ship_winners} SHIP · ${overview.srm_alerts} SRM alert`,
      accent: 'text-emerald-700',
    },
  ];

  return (
    <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
      {cards.map((c) => (
        <div
          key={c.label}
          className="rounded-xl border border-slate-200 bg-white px-4 py-3.5 shadow-sm transition hover:border-slate-300"
        >
          <div className="text-[11px] font-medium uppercase tracking-wider text-slate-500">{c.label}</div>
          <div className={`mt-1 font-mono text-2xl font-semibold tracking-tight tabular ${c.accent ?? 'text-slate-900'}`}>
            {c.value}
          </div>
          <div className="mt-0.5 text-[11px] text-slate-500">{c.sub}</div>
        </div>
      ))}
    </div>
  );
}
