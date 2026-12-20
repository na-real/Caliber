# Caliber — Marketing Campaign Analytics & A/B Testing Workbench

An end-to-end marketing analytics, SQL warehousing, statistical experimentation, and interactive **3D Three.js** dashboard built to mirror real-world fintech experimentation workflows (PayPal / Stripe scale).

> **Why this project exists:** Built to close core Marketing Analytics internship gaps — **SQL**, **Python (pandas / numpy / scipy)**, **hypothesis testing & experimentation rigor**, **Tableau/Power BI star-schema exports**, and **business impact recommendations** — presented inside a crisp, architectural **3D web workbench**.

---

## What It Covers

| Area | Implementation |
| :--- | :--- |
| **SQL Analytics** | Normalized SQLite 3 schema (`sql/01_schema.sql`) + 5 analytical query suites (`CTEs`, window functions, `LAG`, `OVER (PARTITION BY ...)`, funnel drop-off, cohort retention, segment interactions). |
| **Python Pipeline** | Reproducible seeded data generator (`42,000` customers, `82,600` experiment assignments, 28-day daily events) + automated ETL (`python/run_pipeline.py`). |
| **Statistics & A/B Testing** | Two-proportion z-test (pooled H₀ / unpooled CI), **Wilson score 95% CIs**, delta-method relative lift CIs, **Welch's t-test** (AOV & net ARPU), **Benjamini-Hochberg FDR** multiple-testing adjustment, **Sample Ratio Mismatch (SRM)** chi-square diagnostic, achieved power & MDE, and **Simpson's Paradox** detector. |
| **Interactive 3D Dashboard** | Vite + React + TypeScript + **Three.js** daylight architectural stage with 3 modes (**Experiment Towers**, **3D Conversion Funnel**, **Region × Channel Lift Terrain**), raycasting hover tooltips, click-to-select cross-filtering, and camera presets (`Iso`, `Front`, `Top`). |
| **Tableau / Power BI Ready** | Clean star-schema CSV exports in `bi_exports/` plus ready-to-paste **Tableau LOD calculated fields** and **Power BI DAX measures** in [`bi_exports/tableau_powerbi_guide.md`](bi_exports/tableau_powerbi_guide.md). |
| **Business Insights** | Decision engine (`SHIP`, `HOLD`, `EXTEND`, `KILL`), annualized revenue lift estimates, and an interactive **Budget Reallocation Simulator** (diminishing-returns elasticity = `0.82`). |

---

## The 5 Experiment Archetypes

Instead of five unrealistic "everything went up" demos, the dataset models the five decisions analysts actually encounter in production:

1. **`CMP-01` Checkout Cashback Banner** — **SHIP**: Clear statistically significant checkout conversion lift, positive net revenue after promo cost, healthy 30-day retention, high power.
2. **`CMP-02` Pay Later Reminder Email** — **SHIP**: Modest conversion lift paired with a strong **AOV uplift**, driving profitable incremental net revenue with frequency-cap guidance.
3. **`CMP-03` Mobile Push Re-engagement** — **HOLD (SRM + Simpson's Paradox)**: Intentional traffic imbalance (`~52.3%` vs. `47.7%`, χ² SRM alert) and tier mix skew causing **Simpson's Paradox** (aggregate vs. within-tier reversal). Demonstrates why analysts check data quality before trusting p-values.
4. **`CMP-04` Merchant Referral Double-Sided** — **EXTEND**: Smaller sample size produces an inconclusive confidence interval spanning zero with underpowered runtime.
5. **`CMP-05` Rewards Tier Onboarding Wizard** — **KILL**: Statistically significant friction regression hurting first-transaction activation and 30-day retention.

---

## Project Structure

```text
marketing-ab-dashboard/
├── data/
│   ├── generate_data.py        # Deterministic synthetic dataset generator (seed 20260417)
│   └── marketing_analytics.db  # Generated SQLite database
├── sql/
│   ├── 01_schema.sql           # Normalized DDL + indexes
│   ├── 02_campaign_kpis.sql    # Reach, CTR, CVR, ROAS, CPA, net ROI
│   ├── 03_ab_test_summary.sql  # Control vs. treatment arms + traffic share
│   ├── 04_cohort_retention.sql # Monthly cohorts, LAG() MoM change, cumulative revenue
│   ├── 05_funnel_attribution.sql # Multi-stage funnel drop-off rates
│   └── 06_segment_breakdown.sql  # Region × Device interaction lift
├── python/
│   ├── ab_stats.py             # SciPy statistical inference engine
│   ├── business_insights.py    # Automated SHIP / HOLD / EXTEND / KILL logic
│   ├── run_pipeline.py         # End-to-end ETL -> SQL -> Stats -> BI -> JSON
│   └── verify_pipeline.py      # Integrity & sanity assertions
├── bi_exports/
│   ├── *.csv                   # Star-schema Tableau / Power BI flat files
│   └── tableau_powerbi_guide.md
├── web/                        # Vite + React + TypeScript + Three.js 3D website
│   └── src/
│       ├── components/Scene3D.tsx
│       ├── components/ExperimentView.tsx
│       ├── components/SegmentsView.tsx
│       ├── components/InsightsView.tsx
│       ├── components/SqlExplorer.tsx
│       ├── components/PowerLab.tsx
│       └── components/BiExportsView.tsx
├── HANDOFF.md                  # Architecture & quick-takeover summary
└── requirements.txt
```

---

## Running Locally

### 1. Rebuild the Python + SQL + SciPy pipeline
```bash
python -m venv .venv
.venv\Scripts\activate      # Windows (or source .venv/bin/activate on macOS/Linux)
pip install -r requirements.txt
python python/run_pipeline.py
python python/verify_pipeline.py
```

### 2. Launch the Interactive 3D Dashboard
```bash
cd web
npm install
npm run dev
```

Open `http://localhost:5173`.

### 3. Build for Production (GitHub Pages / Vercel / Netlify)
```bash
cd web
npm run build
```

---

## License

MIT — synthetic data only; no proprietary PayPal customer or campaign data is used.
