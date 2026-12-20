# PayPulse — Marketing, Payments & A/B Experimentation Workbench

An end-to-end fintech analytics platform combining **Caliber's** rigorous A/B testing engine & interactive **3D Three.js** workbench with **PayPulse's** payment reliability layer, **20 analytical SQL queries** (SQLite + PostgreSQL DDL), a lightweight **Flask REST API**, and **automated weekly executive digests**.

> **Why this project exists:** Built to cover core fintech Marketing & Payments Analytics workflows — **SQL (20 queries + PostgreSQL DDL)**, **Python (`pandas` / `numpy` / `scipy` / `Flask`)**, **hypothesis testing & experimentation rigor**, **payment authorization & retry recovery analytics**, **automated reporting**, and **Tableau/Power BI star-schema exports** — inside a crisp architectural **3D web workbench**.

---

## What It Covers

| Area | Implementation |
| :--- | :--- |
| **SQL Analytics (20 Queries + PG DDL)** | Normalized SQLite 3 schema (`sql/01_schema.sql`) + PostgreSQL 15+ DDL (`sql/00_postgres_schema.sql`) + **20 portable analytical SQL queries** covering campaign KPIs, A/B summary, cohort retention, funnels, payment reliability, failure reasons, retry recovery, 7-day rolling GMV, RFM segmentation (`NTILE(4)`), promo efficiency, SRM daily drift, and Simpson's Paradox audits. |
| **Payment Intelligence** | Transaction-level `payment_transactions` table (`succeeded`, `failed`, `declined`, `refunded`) across `PayPal Wallet`, `Card`, `Bank Transfer`, and `Pay Later`, with failure reasons, retry recovery tracking, processing fees, and a dedicated **Payment Intelligence** dashboard tab. |
| **Python Pipeline & Automation** | Reproducible data pipeline (`42,000` customers, `82,600` experiment assignments, 28-day events & payment transactions) + automated ETL (`python/run_pipeline.py`) + **weekly executive digest generator** (`python/generate_report.py` → Markdown & HTML). |
| **Flask REST API** | Lightweight read-only API (`api/app.py`) serving live SQLite queries (`/api/payments/methods`, `/api/payments/failures`, `/api/payments/retries`, `/api/segments/rfm`, `/api/sql/<key>`) and experiment endpoints (`/api/experiments`). |
| **Statistics & A/B Testing** | Two-proportion z-test (pooled H₀ / unpooled CI), **Wilson score 95% CIs**, delta-method relative lift CIs, **Welch's t-test** (AOV & net ARPU), **Benjamini-Hochberg FDR** adjustment, **Sample Ratio Mismatch (SRM)** chi-square diagnostic, achieved power & MDE, and **Simpson's Paradox** detector. |
| **Interactive 3D Dashboard** | Vite + React + TypeScript + **Three.js** daylight architectural stage (**Experiment Towers**, **3D Conversion Funnel**, **Region × Channel Lift Terrain**), raycasting tooltips, cross-filtering, **Payment Intelligence**, **SQL Explorer (20 queries)**, **Power Lab**, and **Budget Reallocation Simulator**. |
| **Tableau / Power BI Ready** | Clean star-schema CSV exports in `bi_exports/` (including `fact_payments.csv`) plus **Tableau LOD** and **Power BI DAX** guides in [`bi_exports/tableau_powerbi_guide.md`](bi_exports/tableau_powerbi_guide.md). |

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
│   ├── generate_data.py        # Deterministic benchmark dataset generator (seed 20260417)
│   └── marketing_analytics.db  # Generated SQLite database (5 normalized tables)
├── sql/
│   ├── 00_postgres_schema.sql  # PostgreSQL 15+ DDL
│   ├── 01_schema.sql           # SQLite 3 DDL + indexes
│   └── 02_..21_*.sql           # 20 portable analytical SQL queries
├── api/
│   └── app.py                  # Lightweight Flask REST API over SQLite
├── python/
│   ├── ab_stats.py             # SciPy statistical inference engine
│   ├── business_insights.py    # Automated SHIP / HOLD / EXTEND / KILL logic
│   ├── generate_report.py      # Weekly executive digest generator (Markdown + HTML)
│   ├── run_pipeline.py         # End-to-end ETL -> SQL -> Stats -> BI -> JSON
│   └── verify_pipeline.py      # Integrity & sanity assertions
├── reports/                    # Generated weekly_digest.md & weekly_digest.html
├── bi_exports/
│   ├── *.csv                   # Star-schema Tableau / Power BI flat files (incl. fact_payments.csv)
│   └── tableau_powerbi_guide.md
├── web/                        # Vite + React + TypeScript + Three.js 3D website
│   └── src/
│       ├── components/Scene3D.tsx
│       ├── components/ExperimentView.tsx
│       ├── components/PaymentsView.tsx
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

### 2. Run the Flask API & Weekly Report Generator
```bash
python python/generate_report.py   # Writes reports/weekly_digest.{md,html}
python api/app.py                  # Serves http://127.0.0.1:5050/api/*
```

### 3. Launch the Interactive 3D Dashboard
```bash
cd web
npm install
npm run dev
```

Open `http://localhost:5173`.

### 4. Build for Production (GitHub Pages / Vercel / Netlify)
```bash
cd web
npm run build
```

---

## License

Source code is licensed under the **MIT License**. This project uses a locally generated benchmark dataset modeling fintech payment and experimentation workflows — no proprietary or private PayPal customer or campaign data is included.
