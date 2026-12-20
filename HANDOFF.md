# Caliber — Project Handoff

**Project:** Caliber — Marketing, Payments & A/B Experimentation Workbench  
**Stack:** SQLite 3 + PostgreSQL 15+ DDL, Python 3.13 (`numpy`, `pandas`, `scipy`, `flask`), Vite + React 18 + TypeScript + Tailwind CSS + Three.js.

## Architecture at a Glance

1. **Data Generation (`data/generate_data.py`)**: Deterministic generator (`SEED = 20260417`) creating 42,000 customers, 5 campaigns, 82,600 experiment assignments, 28-day event logs, and 12,009 transaction-level `payment_transactions` (using an isolated RNG stream `SEED + 101` so A/B outcomes stay identical). Models 5 real-world outcomes: `CMP-01` (SHIP), `CMP-02` (SHIP + AOV lift + Pay Later shift), `CMP-03` (HOLD — SRM + Simpson's Paradox), `CMP-04` (EXTEND — underpowered), `CMP-05` (KILL — friction regression).
2. **SQL Layer (`sql/00..21_*.sql`)**: SQLite + PostgreSQL DDLs plus **20 portable analytical queries** covering campaign KPIs, A/B summary, cohort retention, funnels, segments, payment reliability, failure reasons, retry recovery, 7-day rolling GMV, RFM segmentation (`NTILE(4)`), promo efficiency, SRM daily drift, and Simpson's Paradox audits.
3. **Statistical Engine (`python/ab_stats.py`)**: Two-proportion z-test, Wilson score 95% CIs, delta-method relative lift CI, Welch's t-test (AOV & net ARPU), chi-square SRM test, Benjamini-Hochberg FDR q-values, achieved power/MDE, 28-day peeking trajectory, Simpson's Paradox detector.
4. **Orchestrator, API & Reporting**:
   - `python/run_pipeline.py` — ETL → SQLite → 20 SQL queries → SciPy stats → `bi_exports/*.csv` (incl. `fact_payments.csv`) → `web/src/data/analytics.json`.
   - `api/app.py` — lightweight read-only Flask REST API over SQLite (hardened for **SEC-02 through SEC-06**).
   - `python/generate_report.py` — automated weekly executive digest (`reports/weekly_digest.{md,html}`).
5. **Security Regression Tests (`tests/test_security.py`)**: `unittest` suite covering **SEC-02** through **SEC-07** (health endpoint redaction, CORS allowlist, security headers/CSP, global JSON error handlers, bounded pagination & read-only DB timeouts, and `.gitignore` secret protection).
6. **3D Frontend (`web/`)**: Editorial light fintech aesthetic (`#F6F7F9` surface, `#003087` deep navy, `#0070BA` cerulean). Pure Three.js `Scene3D.tsx` + **Payment Intelligence** (`PaymentsView.tsx`), **A/B Analysis**, **Segments & Paradox**, **Recommendations**, **SQL Queries (20)**, **Power Lab**, and **Tableau / Power BI**.

## Security Boundaries

- The repository contains a benchmark SQLite database and precomputed JSON imported by the frontend. Treat both as **public**.
- Never add real customer, payment, personal, or confidential data to Git, static assets, or browser bundles.
- The project is **not** ready to handle real user accounts or private data without server-side authentication, authorization, per-user data isolation, rate limiting, a production WSGI server behind TLS, and privacy controls.
- `.gitignore` protects against future accidental additions; it does not untrack already-committed files or erase Git history.
- Before any real-data deployment, move private data out of the repository and frontend, use PostgreSQL over TLS with least-privilege DB roles, and enforce host-level HTTP headers (`frame-ancestors`, HSTS).

## Quick Verification Commands

```bash
python python/verify_pipeline.py
python -m unittest tests.test_security -v
python python/generate_report.py
cd web && npm ci && npm run build
```

Run dependency/security scanners (`npm audit`, `pip-audit`, Semgrep, Gitleaks, Trivy) in the development/CI environment and record exact results. Never report a scan as passed if it was not run.
