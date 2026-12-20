# Caliber — Security Findings Register

Tracks security and supply-chain findings, remediation status, and verification evidence across Caliber's production-readiness work.

> **Important:** Caliber currently uses a synthetic benchmark dataset. Passing CI/CD or local tests does **not** make Caliber safe for real customer data until **SEC-01**, **SEC-10**, PostgreSQL tenancy/RLS, and live staging verification are complete.

| ID | Finding | Severity | Status | Evidence / Verification |
| :--- | :--- | :---: | :---: | :--- |
| **SEC-01** | Missing authentication, authorization, and rate limiting on Flask API | **High** *(real data)* | **Open** *(Planned: Steps 3–4)* | No auth middleware or ownership checks exist in `api/app.py` yet. |
| **SEC-02** | `/api/health` disclosed absolute DB path & table row counts | **Medium** | **Fixed** | Returns only `{"status": "ok"}` / `503`. Verified by `tests.test_security.test_sec02_health_no_internal_details`. |
| **SEC-03** | Wildcard CORS (`*`) | **Medium** | **Fixed** | Replaced with `PAYPULSE_ALLOWED_ORIGINS` allowlist in `api/app.py`. Verified by `test_sec03_cors_allowlist`. |
| **SEC-04** | Missing security headers & CSP | **Medium** | **Fixed (Partial)** | API headers + `web/index.html` CSP meta tag added (`test_sec04_security_headers`). Host-level `HSTS` & `frame-ancestors` still required at proxy/CDN. |
| **SEC-05** | Missing global JSON error handlers | **Low** | **Fixed** | Added `404`, `405`, `FileNotFoundError`, `sqlite3.Error`, and `Exception` handlers. Verified by `test_sec05_global_json_error_handlers`. |
| **SEC-06** | Unpaginated SQL API & missing DB timeouts | **Low** | **Fixed** | Added `limit` (default `100`, max `500`), `offset`, read-only SQLite URI, `5s` timeout & `PRAGMA busy_timeout`. Verified by `test_sec06_bounded_pagination_and_timeouts`. |
| **SEC-07** | `.gitignore` missing secret/key exclusions | **Low** | **Fixed** | Added `.env*`, `*.pem`, `*.key`, `*.pfx`, `*.p12`, `credentials.json`, `secrets/`. Verified by `test_sec07_gitignore_protects_secrets`. |
| **SEC-08** | Werkzeug dev server (`app.run`) entrypoint | **Low** | **Mitigated (Step 1)** | Added non-root multi-stage `Dockerfile`, `gunicorn.conf.py`, and `requirements-prod.txt`. Docker build unverified locally until run on Docker host. |
| **SEC-09** | `SELECT COUNT(*) FROM {tbl}` pattern in helper scripts | **Informational** | **Fixed (API) / Open (verify script)** | Removed from `api/app.py` during SEC-02 fix; `python/verify_pipeline.py` still loops over a hardcoded literal list. |
| **SEC-10** | Benchmark SQLite DB & `analytics.json` tracked in Git / bundled in JS | **Informational** *(High if real PII)* | **Mitigated (Schema Ready)** | Public benchmark DB stays SQLite-only. PostgreSQL multi-tenant schema, `FORCE ROW LEVEL SECURITY`, append-only `audit_logs`, least-privilege `caliber_app` role, and TLS-enforced `api/db.py` added in Phase 3 (CI integration job tests against `postgres:16`). |
| **SEC-11** | External Google Fonts without self-hosting | **Informational** | **Accepted (Low Risk)** | Allowed explicitly in CSP; self-hosting optional later. |
| **SC-01** | Unpinned Python dependencies | **Low** | **Fixed (Step 1)** | Added `requirements.lock.txt` with exact verified versions (hash pinning planned as follow-up). |
| **SC-03** | No CI/CD security gates or Dependabot | **Low** | **Mitigated (Step 1)** | Added `.github/workflows/ci.yml` (pytest/unittest, verify, build, pip-audit, npm audit, Gitleaks, Semgrep, Trivy), `codeql.yml`, and `dependabot.yml`. |
| **SC-04** | GitHub Actions SHA pinning | **Informational** | **Open** | Workflows use major release tags (`@v4`, `@v5`, `@v2`, `@v3`, `0.28.0`); pin to immutable commit SHAs via Dependabot/StepSecurity. |
| **SC-05** | `gitleaks` & `trivy` not installed locally | **Informational** | **Unverified Locally** | Configured in GitHub Actions `ci.yml`; first execution occurs when PR runs on GitHub. |
