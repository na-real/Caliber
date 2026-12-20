# Caliber — Project Handoff

**Project:** Caliber — Marketing Campaign Analytics & A/B Testing Workbench  
**Stack:** SQLite 3, Python 3.13 (NumPy, pandas, SciPy), Vite, React 18, TypeScript, Tailwind CSS, Three.js.

## Current repository state

The published `main` branch is a frontend + analytics portfolio project. The GitHub tree inspected for this handoff did not contain `api/app.py` or `tests/test_security.py`. A separate local development report described SEC-02 through SEC-07 as implemented and tested, but those exact changes are not present in the published repository and have not been independently verified here.

## Security boundaries

- The repository contains a synthetic benchmark SQLite database and precomputed JSON imported by the frontend. Treat both as public.
- Never add real customer, payment, personal, or confidential data to Git, static assets, or browser bundles.
- The project is not ready to handle real user accounts or private data without server-side authentication, authorization, per-user data isolation, rate limiting, secure deployment, and privacy controls.
- `.gitignore` protects future accidental additions; it does not untrack files or erase historical Git objects.
- Before a real-data deployment, move private data out of the repository and frontend, remove sensitive history if any real data was ever committed, and use an authenticated backend with least-privilege database access.

## Local checks

```bash
python python/verify_pipeline.py
cd web && npm ci && npm run build
```

Run security scanners (for example npm audit, pip-audit, Gitleaks, Semgrep, and Trivy) in the development/CI environment and record the exact results. Do not report a scan as passed if it was not run.

## Next engineering steps

1. Transfer the exact locally tested Flask API and security regression tests into this repository, if that backend is still intended to be part of Caliber.
2. Verify SEC-02 through SEC-07 against the checked-in files and rerun the tests.
3. Run dependency and secret scans.
4. Configure production host-level HTTP headers and TLS if deploying.
5. Implement and test authentication, authorization, user isolation, and rate limiting before adding any private user/customer data.
