# Caliber — Marketing Campaign Analytics & A/B Testing Workbench

An end-to-end marketing analytics, SQL warehousing, statistical experimentation, and interactive **3D Three.js** dashboard built to mirror real-world fintech experimentation workflows.

> **Portfolio demo notice:** This repository currently uses locally generated synthetic benchmark data. The committed SQLite database and precomputed analytics JSON are intended only for fictional/demo data. **Do not put real customer, payment, personal, confidential, or production data in this repository or frontend bundle.** Anything committed to Git or bundled into a browser application must be treated as publicly accessible.

## Security status and operating boundaries

This repository is currently a **public, read-only portfolio demo**. It is not designed to store real user accounts or customer/payment data.

- The published repository does not currently include the Flask API implementation or the reported SEC-02–SEC-06 regression tests. Those local changes must be transferred from the development workspace and tested before they can be considered part of this repository.
- Do not expose a future API with real/private data until server-side authentication, authorization/ownership checks, rate limiting, production hosting, TLS, and appropriate logging are implemented and tested.
- The benchmark SQLite database and `web/src/data/analytics.json` are intentionally committed for this demo. They contain synthetic data only. Remove them from Git history and stop bundling data in the frontend before introducing real data.
- Keep secrets in environment/host secret storage. Never commit `.env`, credentials, tokens, private keys, or production configuration.
- The `.gitignore` rules reduce accidental additions; they do not remove secrets or sensitive data already tracked in Git history.
- Security scans and deployment checks must be run in the actual build environment. Do not infer a clean result from an unavailable scanner.

## Security baseline

Use these references when assessing changes:

- OWASP Application Security Verification Standard (ASVS): https://owasp.org/www-project-application-security-verification-standard/
- OWASP Top 10: https://owasp.org/www-project-top-ten/
- OWASP API Security Top 10: https://owasp.org/www-project-api-security/
- OWASP Web Security Testing Guide: https://owasp.org/www-project-web-security-testing-guide/

For any security remediation, record the finding, affected component, evidence, fix, regression test, and verification result. Never claim the application is completely secure; report the scope and limitations of testing.

---

## What It Covers

| Area | Implementation |
| :--- | :--- |
| **SQL Analytics** | Normalized SQLite 3 schema and analytical query suites (CTEs, window functions, funnel drop-off, cohort retention, segment interactions). |
| **Python Pipeline** | Reproducible seeded synthetic data generator and automated ETL. |
| **Statistics & A/B Testing** | Statistical inference, confidence intervals, multiple-testing adjustment, SRM diagnostics, power/MDE, and Simpson's Paradox detection. |
| **Interactive 3D Dashboard** | Vite + React + TypeScript + Three.js interactive analytics workbench. |
| **Tableau / Power BI Ready** | Star-schema CSV exports and calculated-field guidance. |
| **Business Insights** | Decision engine and budget reallocation simulator. |

## Running Locally

### Python + SQL + statistics pipeline

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python python/run_pipeline.py
python python/verify_pipeline.py
```

### Frontend

```bash
cd web
npm ci
npm run dev
```

Open http://localhost:5173.

### Production build

```bash
cd web
npm ci
npm run build
```

## License

MIT — synthetic data only; no proprietary customer or payment data is used.
