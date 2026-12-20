import { useState } from 'react';
import { Copy, Check, Database } from 'lucide-react';
import type { SqlQueryResult } from '../types/analytics';

interface SqlExplorerProps {
  queries: Record<string, SqlQueryResult>;
}

export function SqlExplorer({ queries }: SqlExplorerProps) {
  const keys = Object.keys(queries);
  const [activeKey, setActiveKey] = useState<string>(keys[0] ?? '');
  const [copied, setCopied] = useState(false);

  const current = queries[activeKey];
  if (!current) return null;

  const handleCopy = () => {
    navigator.clipboard?.writeText(current.sql);
    setCopied(true);
    setTimeout(() => setCopied(false), 1600);
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2">
        {keys.map((k) => (
          <button
            key={k}
            onClick={() => setActiveKey(k)}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium transition ${
              activeKey === k
                ? 'border-[#003087] bg-[#003087] text-white'
                : 'border-slate-200 bg-white text-slate-700 hover:border-slate-300'
            }`}
          >
            <Database className="h-3.5 w-3.5 opacity-80" />
            {queries[k].title}
          </button>
        ))}
      </div>

      {/* SQL Code Block */}
      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
        <div className="flex items-center justify-between border-b border-slate-200 bg-slate-50 px-4 py-2.5">
          <div className="flex items-center gap-2">
            <span className="font-mono text-xs font-semibold text-slate-700">{current.filename}</span>
            <span className="rounded bg-slate-200/70 px-1.5 py-0.5 font-mono text-[10px] text-slate-600">
              SQLite 3
            </span>
          </div>
          <button
            onClick={handleCopy}
            className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2.5 py-1 text-[11px] font-medium text-slate-600 transition hover:bg-slate-50"
          >
            {copied ? <Check className="h-3 w-3 text-emerald-600" /> : <Copy className="h-3 w-3" />}
            {copied ? 'Copied' : 'Copy SQL'}
          </button>
        </div>
        <pre className="max-h-72 overflow-auto bg-[#0F172A] p-4 font-mono text-[12px] leading-relaxed text-slate-100">
          <code>{current.sql}</code>
        </pre>
      </div>

      {/* Results Table */}
      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
        <div className="flex items-center justify-between border-b border-slate-200 px-4 py-2.5">
          <span className="text-xs font-semibold text-slate-900">
            Query Output · {current.rows.length} rows
          </span>
          <span className="text-[11px] text-slate-400">Executed directly against data/marketing_analytics.db</span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 bg-slate-50 text-[10px] font-semibold uppercase tracking-wider text-slate-500">
              <tr>
                {current.columns.map((col) => (
                  <th key={col} className="whitespace-nowrap px-3.5 py-2.5">
                    {col}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 font-mono text-[11px] tabular">
              {current.rows.slice(0, 20).map((row, idx) => (
                <tr key={idx} className="hover:bg-slate-50/80">
                  {current.columns.map((col) => {
                    const v = row[col];
                    return (
                      <td key={col} className="whitespace-nowrap px-3.5 py-2 text-slate-700">
                        {v === null || v === undefined ? '—' : typeof v === 'number' ? v.toLocaleString() : String(v)}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
