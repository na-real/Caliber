# Caliber — Marketing, Payments & A/B Experimentation Workbench

An end-to-end fintech analytics platform combining a rigorous **A/B testing engine**, interactive **3D Three.js** workbench, **payment reliability analytics**, **20 analytical SQL queries** (SQLite + PostgreSQL DDL), a lightweight **Flask REST API**, and **automated weekly executive digests**.

> **Why this project exists:** Built to cover core fintech Marketing & Payments Analytics workflows — **SQL (20 queries + PostgreSQL DDL)**, **Python (`pandas` / `numpy` / `scipy` / `Flask`)**, **hypothesis testing & experimentation rigor**, **payment authorization & retry recovery analytics**, **automated reporting**, and **Tableau/Power BI star-schema exports** — inside a crisp architectural **3D web workbench**.

---

## Security & Data Boundaries

- **Benchmark data only:** This repository uses a locally generated benchmark dataset (`SEED = 20260417`) modeling fintech campaign and payment workflows. No proprietary or private customer/payment data is included.
- **Public portfolio scope:** `data/marketing_analytics.db` and `web/src/data/analytics.json` are committed intentionally so the demo and BI exports work out of the box. **Never** commit real PII, payment records, or secrets to Git or bundle them into the frontend.
- **Implemented API hardening (SEC-02 – SEC-07):** Minimal `/api/health` response, environment-configured CORS allowlist, baseline security headers & CSP, global JSON error handlers, bounded pagination with read-only SQLite URI access & timeouts, and `.gitignore` secret exclusions — covered by `tests/test_security.py`.
- **Not yet ready for real user accounts:** Authentication, authorization, rate limiting, production WSGI/TLS deployment, and CI secret/dependency scanning are required before handling private data.
- **References:**
  - OWASP Top 10: https://owasp.org/www-project-top-ten/
  - OWASP API Security Top 10: https://owasp.org/www-project-api-security/
  - OWASP Web Security Testing Guide: https://owasp.org/www-project-web-security-testing-guide/

---

## What It Covers

| Area | Implementation |
| :--- | :--- |
| **SQL Analytics (20 Queries + PG DDL)** | Normalized SQLite 3 schema (`sql/01_schema.sql`) + PostgreSQL 15+ DDL (`sql/00_postgres_schema.sql`) + **20 portable analytical SQL queries** covering campaign KPIs, A/B summary, cohort retention, funnels, payment reliability, failure reasons, retry recovery, 7-day rolling GMV, RFM segmentation (`NTILE(4)`), promo efficiency, SRM daily drift, and Simpson's Paradox audits. |
| **Payment Intelligence** | Transaction-level `payment_transactions` table (`succeeded`, `failed`, `declined`, `refunded`) across `PayPal Wallet`, `Card`, `Bank Transfer`, and `Pay Later`, with failure reasons, retry recovery tracking, processing fees, and a dedicated **Payment Intelligence** dashboard tab. |
| **Python Pipeline & Automation** | Reproducible data pipeline (`42,000` customers, `82,600` experiment assignments, 28-day events & `12,009` payment attempts) + automated ETL (`python/run_pipeline.py`) + **weekly executive digest generator** (`python/generate_report.py` → Markdown & HTML). |
| **Flask REST API** | Hardened read-only API (`api/app.py`) serving live SQLite queries (`/api/payments/methods`, `/api/payments/failures`, `/api/payments/retries`, `/api/segments/rfm`, `/api/sql/<key>`) and experiment endpoints (`/api/experiments`). |
| **Statistics & A/B Testing** | Two-proportion z-test (pooled H₀ / unpooled CI), **Wilson score 95% CIs**, delta-method relative lift CIs, **Welch's t-test** (AOV & net ARPU), **Benjamini-Hochberg FDR** adjustment, **Sample Ratio Mismatch (SRM)** chi-square diagnostic, achieved power & MDE, and **Simpson's Paradox** detector. |
| **Interactive 3D Dashboard** | Vite + React + TypeScript + **Three.js** daylight architectural stage (**Experiment Towers**, **3D Conversion Funnel**, **Region × Channel Lift Terrain**), raycasting tooltips, cross-filtering, **Payment Intelligence**, **SQL Explorer (20 queries)**, **Power Lab**, and **Budget Reallocation Simulator**. |
| **Tableau / Power BI Ready** | Clean star-schema CSV exports in `bi_exports/` (including `fact_payments.csv`) plus **Tableau LOD** and **Power BI DAX** guides in [`bi_exports/tableau_powerbi_guide.md`](bi_exports/tableau_powerbi_guide.md). |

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
│   └── app.py                  # Hardened read-only Flask REST API over SQLite
├── tests/
│   └── test_security.py        # Security regression suite (SEC-02 through SEC-07)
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
├── HANDOFF.md                  # Architecture, security boundaries & takeover summary
└── requirements.txt
```

---

## Running Locally

### 1. Rebuild & verify the Python + SQL + SciPy pipeline
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python python/run_pipeline.py
python python/verify_pipeline.py
python -m unittest tests.test_security -v
```

### 2. Run the Flask API & Weekly Report Generator
```bash
python python/generate_report.py   # Writes reports/weekly_digest.{md,html}
python api/app.py                  # Serves http://127.0.0.1:5050/api/*
```

### 3. Launch the Interactive 3D Dashboard
```bash
cd web
npm ci
npm run dev
```

Open `http://localhost:5173`.

### 4. Build for Production
```bash
cd web
npm ci
npm run build
```

---

## License

Source code is licensed under the **MIT License**. This project uses a locally generated benchmark dataset modeling fintech payment and experimentation workflows — no proprietary or private customer or campaign data is included.
