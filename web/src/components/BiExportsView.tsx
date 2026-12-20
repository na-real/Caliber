import { FileSpreadsheet } from 'lucide-react';
import type { AnalyticsPayload } from '../types/analytics';

interface BiExportsViewProps {
  biFiles: AnalyticsPayload['bi_files'];
}

export function BiExportsView({ biFiles }: BiExportsViewProps) {
  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h3 className="text-sm font-semibold text-slate-900">Tableau &amp; Power BI Star-Schema Exports</h3>
        <p className="mt-1 text-xs text-slate-500">
          Pre-aggregated flat files in <code className="font-mono text-slate-700">bi_exports/</code> generated automatically by Python
        </p>

        <div className="mt-4 divide-y divide-slate-100">
          {biFiles.map((f) => (
            <div key={f.file} className="flex items-start gap-3 py-3">
              <div className="rounded-lg bg-[#E6F2FA] p-2 text-[#003087]">
                <FileSpreadsheet className="h-4 w-4" />
              </div>
              <div>
                <div className="font-mono text-xs font-semibold text-slate-900">{f.file}</div>
                <div className="mt-0.5 text-xs text-slate-500">{f.desc}</div>
              </div>
            </div>
          ))}
        </div>
      </div>

      <div className="space-y-4">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h3 className="text-sm font-semibold text-slate-900">Tableau Calculated Fields</h3>
          <pre className="mt-3 overflow-auto rounded-lg bg-[#0F172A] p-3.5 font-mono text-[11px] leading-relaxed text-slate-100">{`// Relative Lift (%)
([Treatment CVR] - [Control CVR]) / [Control CVR]

// Control CVR (Fixed LOD)
{ FIXED [campaign_id] : SUM(IF [variant]="control" THEN [conversions] END) }
/ { FIXED [campaign_id] : SUM(IF [variant]="control" THEN [users_exposed] END) }

// ROAS
SUM([net_revenue_usd]) / (MAX([budget_usd]) + SUM([discount_usd]))`}</pre>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h3 className="text-sm font-semibold text-slate-900">Power BI DAX Measures</h3>
          <pre className="mt-3 overflow-auto rounded-lg bg-[#0F172A] p-3.5 font-mono text-[11px] leading-relaxed text-slate-100">{`CVR = DIVIDE(SUM(fact_experiments[conversions]), SUM(fact_experiments[users_exposed]), 0)
Control CVR = CALCULATE([CVR], fact_experiments[variant] = "control")
Treatment CVR = CALCULATE([CVR], fact_experiments[variant] = "treatment")
Relative Lift % = DIVIDE([Treatment CVR] - [Control CVR], [Control CVR], 0)`}</pre>
        </div>
      </div>
    </div>
  );
}
