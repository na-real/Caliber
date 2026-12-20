# Project Handoff Summary

**Project:** `Caliber — Marketing Campaign Analytics & A/B Testing Workbench`  
**Path:** `C:\Users\Vandita Mamgain\.gemini\antigravity\scratch\marketing-ab-dashboard`  
**Stack:** SQLite 3, Python 3.13 (`numpy`, `pandas`, `scipy`), Vite + React 18 + TypeScript + Tailwind CSS + Three.js.

## Architecture at a Glance

1. **Data Generation (`data/generate_data.py`)**: Deterministic generator (`SEED = 20260417`) creating 42,000 customers, 5 campaigns, 82,600 experiment assignments, and 28-day event logs. Designed around 5 real-world outcomes: `CMP-01` (SHIP), `CMP-02` (SHIP + AOV lift), `CMP-03` (HOLD — SRM + Simpson's Paradox), `CMP-04` (EXTEND — underpowered), `CMP-05` (KILL — friction regression).
2. **SQL Layer (`sql/01..06_*.sql`)**: Schema DDL, campaign KPIs/ROAS, A/B summary, cohort retention with `LAG` & running sum window functions, multi-stage funnel attribution, and Region × Device segment breakdown.
3. **Statistical Engine (`python/ab_stats.py`)**: Two-proportion z-test, Wilson score 95% CIs, delta-method relative lift CI, Welch's t-test (AOV & net ARPU), chi-square SRM test, Benjamini-Hochberg FDR q-values, achieved power/MDE, 28-day peeking trajectory, Simpson's Paradox detector.
4. **Orchestrator (`python/run_pipeline.py`)**: Runs generation → SQLite load → SQL execution → SciPy stats → `bi_exports/*.csv` → `web/src/data/analytics.json`.
5. **3D Frontend (`web/`)**: Editorial light fintech aesthetic (`#F6F7F9` surface, `#003087` deep navy, `#0070BA` cerulean, semantic emerald/amber/crimson). Pure Three.js `Scene3D.tsx` supports `towers`, `funnel`, and `terrain` modes with raycasting hover tooltips, click-to-select cross-filtering, OrbitControls, and camera presets.

## Quick Verification Commands

- Backend: `.venv\Scripts\python.exe python\verify_pipeline.py`
- Frontend: `cd web && npm run build`

## Potential Next Steps

- Connect GitHub remote and push (`git remote add origin <url> && git push -u origin main`).
- Deploy `web/dist` to Vercel or GitHub Pages for a live portfolio link.
- Open `bi_exports/*.csv` in Tableau Public and publish a companion workbook link in `README.md`.
- Add unit tests for `python/ab_stats.py` edge cases (zero conversions, extreme sample ratios).
