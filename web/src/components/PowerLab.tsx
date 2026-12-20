import { useMemo, useState } from 'react';

// Inverse normal approximations for common significance & power levels
function zForAlpha(alpha: number): number {
  if (alpha <= 0.01) return 2.5758;
  if (alpha <= 0.05) return 1.96;
  return 1.6449;
}
function zForPower(power: number): number {
  if (power >= 0.9) return 1.2816;
  if (power >= 0.85) return 1.0364;
  return 0.8416;
}

export function PowerLab() {
  const [baseCvr, setBaseCvr] = useState(8.5);
  const [relMde, setRelMde] = useState(8.0);
  const [alpha, setAlpha] = useState(0.05);
  const [power, setPower] = useState(0.8);
  const [dailyTraffic, setDailyTraffic] = useState(4000);

  const calc = useMemo(() => {
    const p1 = baseCvr / 100;
    const p2 = Math.min(0.99, p1 * (1 + relMde / 100));
    const diff = p2 - p1;
    const zA = zForAlpha(alpha);
    const zB = zForPower(power);
    const nPerArm =
      diff > 0
        ? Math.ceil(((zA + zB) ** 2 * (p1 * (1 - p1) + p2 * (1 - p2))) / (diff * diff))
        : 0;
    const totalN = nPerArm * 2;
    const days = Math.ceil(totalN / Math.max(100, dailyTraffic));
    return { p2Pct: p2 * 100, nPerArm, totalN, days };
  }, [baseCvr, relMde, alpha, power, dailyTraffic]);

  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
      <div className="space-y-5 rounded-xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-2">
        <div>
          <h3 className="text-sm font-semibold text-slate-900">A/B Test Sample Size &amp; Power Calculator</h3>
          <p className="text-xs text-slate-500">
            Two-sided z-test sizing to prevent underpowered launches like CMP-04 (Merchant Referral)
          </p>
        </div>

        <div className="grid grid-cols-1 gap-5 sm:grid-cols-2">
          <div className="space-y-1.5">
            <div className="flex justify-between text-xs">
              <span className="font-medium text-slate-700">Baseline Conversion Rate</span>
              <span className="font-mono font-semibold text-[#003087]">{baseCvr.toFixed(1)}%</span>
            </div>
            <input
              type="range"
              min={1}
              max={25}
              step={0.5}
              value={baseCvr}
              onChange={(e) => setBaseCvr(Number(e.target.value))}
              className="studio-slider w-full"
            />
          </div>

          <div className="space-y-1.5">
            <div className="flex justify-between text-xs">
              <span className="font-medium text-slate-700">Minimum Detectable Effect (Rel.)</span>
              <span className="font-mono font-semibold text-[#003087]">+{relMde.toFixed(1)}%</span>
            </div>
            <input
              type="range"
              min={2}
              max={25}
              step={0.5}
              value={relMde}
              onChange={(e) => setRelMde(Number(e.target.value))}
              className="studio-slider w-full"
            />
          </div>

          <div className="space-y-1.5">
            <div className="flex justify-between text-xs">
              <span className="font-medium text-slate-700">Daily Eligible Users (Both Arms)</span>
              <span className="font-mono font-semibold text-[#003087]">{dailyTraffic.toLocaleString()}</span>
            </div>
            <input
              type="range"
              min={500}
              max={25000}
              step={500}
              value={dailyTraffic}
              onChange={(e) => setDailyTraffic(Number(e.target.value))}
              className="studio-slider w-full"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="text-[11px] font-medium text-slate-600">Significance (α)</label>
              <select
                value={alpha}
                onChange={(e) => setAlpha(Number(e.target.value))}
                className="mt-1 w-full rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 font-mono text-xs text-slate-800"
              >
                <option value={0.01}>0.01 (99%)</option>
                <option value={0.05}>0.05 (95%)</option>
                <option value={0.1}>0.10 (90%)</option>
              </select>
            </div>
            <div>
              <label className="text-[11px] font-medium text-slate-600">Power (1 − β)</label>
              <select
                value={power}
                onChange={(e) => setPower(Number(e.target.value))}
                className="mt-1 w-full rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 font-mono text-xs text-slate-800"
              >
                <option value={0.8}>80%</option>
                <option value={0.85}>85%</option>
                <option value={0.9}>90%</option>
              </select>
            </div>
          </div>
        </div>
      </div>

      <div className="flex flex-col justify-between rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
            Required Sample / Arm
          </div>
          <div className="mt-1 font-mono text-3xl font-semibold tabular text-[#003087]">
            {calc.nPerArm.toLocaleString()}
          </div>
          <div className="mt-1 text-xs text-slate-500">
            Total needed: <span className="font-mono font-medium text-slate-700">{calc.totalN.toLocaleString()}</span> users
          </div>
        </div>

        <div className="mt-5 space-y-2 border-t border-slate-100 pt-4 text-xs">
          <div className="flex justify-between">
            <span className="text-slate-500">Target Treatment CVR</span>
            <span className="font-mono font-semibold tabular text-emerald-700">{calc.p2Pct.toFixed(2)}%</span>
          </div>
          <div className="flex justify-between">
            <span className="text-slate-500">Estimated Runtime</span>
            <span className="font-mono font-semibold tabular text-slate-900">
              {calc.days} days ({(calc.days / 7).toFixed(1)} wks)
            </span>
          </div>
        </div>
      </div>
    </div>
  );
}
