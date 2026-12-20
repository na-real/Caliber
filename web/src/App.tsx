import { useState } from 'react';
import { BarChart3, Calculator, CreditCard, Database, FileSpreadsheet, Layers, Lightbulb } from 'lucide-react';
import rawData from './data/analytics.json';
import type { AnalyticsPayload } from './types/analytics';
import { Scene3D, type SceneMode } from './components/Scene3D';
import { KpiRibbon } from './components/KpiRibbon';
import { ExperimentView } from './components/ExperimentView';
import { PaymentsView } from './components/PaymentsView';
import { SqlExplorer } from './components/SqlExplorer';
import { SegmentsView } from './components/SegmentsView';
import { InsightsView } from './components/InsightsView';
import { PowerLab } from './components/PowerLab';
import { BiExportsView } from './components/BiExportsView';

const data = rawData as unknown as AnalyticsPayload;

type TabId = 'experiments' | 'payments' | 'segments' | 'insights' | 'sql' | 'power' | 'bi';

const TABS: { id: TabId; label: string; icon: typeof BarChart3 }[] = [
  { id: 'experiments', label: 'A/B Analysis', icon: BarChart3 },
  { id: 'payments', label: 'Payment Intelligence', icon: CreditCard },
  { id: 'segments', label: 'Segments & Paradox', icon: Layers },
  { id: 'insights', label: 'Recommendations', icon: Lightbulb },
  { id: 'sql', label: 'SQL Queries (20)', icon: Database },
  { id: 'power', label: 'Power Lab', icon: Calculator },
  { id: 'bi', label: 'Tableau / Power BI', icon: FileSpreadsheet },
];

export default function App() {
  const [selectedCampaignId, setSelectedCampaignId] = useState<string>(data.experiments[0].campaign_id);
  const [sceneMode, setSceneMode] = useState<SceneMode>('towers');
  const [activeTab, setActiveTab] = useState<TabId>('experiments');

  const selectedExperiment =
    data.experiments.find((e) => e.campaign_id === selectedCampaignId) ?? data.experiments[0];

  return (
    <div className="min-h-screen bg-[#F6F7F9] text-slate-900">
      {/* Crisp Editorial Top Header */}
      <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/95 backdrop-blur-sm">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <div className="flex items-center gap-3">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#003087] font-mono text-sm font-bold text-white">
              P
            </div>
            <div>
              <h1 className="text-sm font-semibold tracking-tight text-slate-900 sm:text-base">
                PayPulse <span className="font-normal text-slate-400">/</span>{' '}
                <span className="font-medium text-slate-600">Marketing, Payments &amp; A/B Workbench</span>
              </h1>
              <p className="text-[11px] text-slate-500">
                {data.meta.window} · {data.meta.total_customers.toLocaleString()} customers ·{' '}
                {data.meta.total_assignments.toLocaleString()} assignments
                {data.meta.total_transactions ? ` · ${data.meta.total_transactions.toLocaleString()} payments` : ''}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2 text-[11px]">
            <span className="rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1 font-mono text-slate-600">
              SQLite · PostgreSQL · Flask
            </span>
            <span className="rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1 font-mono text-slate-600">
              SciPy · Three.js 3D
            </span>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl space-y-5 px-4 py-5 sm:px-6">
        {/* Portfolio KPI Strip */}
        <KpiRibbon overview={data.overview} />

        {/* Interactive 3D Data Stage */}
        <Scene3D
          experiments={data.experiments}
          matrix={data.region_channel_matrix}
          selectedCampaignId={selectedCampaignId}
          onSelectCampaign={setSelectedCampaignId}
          mode={sceneMode}
          onModeChange={setSceneMode}
        />

        {/* Analytical Tabs */}
        <div className="border-b border-slate-200">
          <nav className="-mb-px flex gap-1 overflow-x-auto" aria-label="Workbench sections">
            {TABS.map(({ id, label, icon: Icon }) => {
              const active = activeTab === id;
              return (
                <button
                  key={id}
                  onClick={() => setActiveTab(id)}
                  className={`inline-flex shrink-0 items-center gap-1.5 border-b-2 px-3.5 py-2.5 text-xs font-medium transition ${
                    active
                      ? 'border-[#003087] text-[#003087]'
                      : 'border-transparent text-slate-500 hover:border-slate-300 hover:text-slate-800'
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  {label}
                </button>
              );
            })}
          </nav>
        </div>

        {/* Active Panel */}
        <section className="pb-10">
          {activeTab === 'experiments' && (
            <ExperimentView
              experiments={data.experiments}
              selected={selectedExperiment}
              onSelect={setSelectedCampaignId}
            />
          )}
          {activeTab === 'payments' && <PaymentsView payments={data.payments} />}
          {activeTab === 'segments' && (
            <SegmentsView
              experiments={data.experiments}
              selected={selectedExperiment}
              onSelect={setSelectedCampaignId}
            />
          )}
          {activeTab === 'insights' && (
            <InsightsView recommendations={data.recommendations} experiments={data.experiments} />
          )}
          {activeTab === 'sql' && <SqlExplorer queries={data.sql_queries} />}
          {activeTab === 'power' && <PowerLab />}
          {activeTab === 'bi' && <BiExportsView biFiles={data.bi_files} />}
        </section>
      </main>

      <footer className="border-t border-slate-200 bg-white py-4">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-2 px-4 text-[11px] text-slate-500 sm:px-6">
          <span>PayPulse (Caliber Engine) · Marketing, Payments &amp; Experimentation Analytics</span>
          <span className="font-mono">
            Modeled benchmark dataset (seed 20260417) · Updated {data.meta.generated_at}
          </span>
        </div>
      </footer>
    </div>
  );
}
