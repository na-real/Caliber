"""Regression tests for Caliber security hardening (SEC-02 through SEC-07)."""

from __future__ import annotations

import pathlib
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from api import app as api_module


class SecurityHardeningTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = api_module.app.test_client()

    def test_sec02_health_no_internal_details(self) -> None:
        resp = self.client.get("/api/health")
        self.assertEqual(resp.status_code, 200)
        body = resp.get_json()
        self.assertEqual(body, {"status": "ok"})
        raw_text = resp.get_data(as_text=True)
        for forbidden in ("db_path", "table_counts", "available_sql_queries", "Users", ".db"):
            self.assertNotIn(forbidden, raw_text)

    def test_sec03_cors_allowlist(self) -> None:
        ok_resp = self.client.get("/api/health", headers={"Origin": "http://localhost:5173"})
        self.assertEqual(ok_resp.headers.get("Access-Control-Allow-Origin"), "http://localhost:5173")
        self.assertIn("Origin", ok_resp.headers.get("Vary", ""))

        blocked_resp = self.client.get("/api/health", headers={"Origin": "https://untrusted.example"})
        self.assertIsNone(blocked_resp.headers.get("Access-Control-Allow-Origin"))

        no_origin_resp = self.client.get("/api/health")
        self.assertNotEqual(no_origin_resp.headers.get("Access-Control-Allow-Origin"), "*")

    def test_sec04_security_headers(self) -> None:
        resp = self.client.get("/api/health")
        self.assertEqual(resp.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(resp.headers.get("X-Frame-Options"), "DENY")
        self.assertEqual(resp.headers.get("Referrer-Policy"), "strict-origin-when-cross-origin")
        self.assertEqual(resp.headers.get("Content-Security-Policy"), "default-src 'none'; frame-ancestors 'none'")
        self.assertEqual(resp.headers.get("Cache-Control"), "no-store")
        index_html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
        self.assertIn("Content-Security-Policy", index_html)
        self.assertIn("object-src 'none'", index_html)

    def test_sec05_global_json_error_handlers(self) -> None:
        resp_404 = self.client.get("/api/does-not-exist")
        self.assertEqual(resp_404.status_code, 404)
        self.assertEqual(resp_404.get_json(), {"error": "Resource not found"})

        resp_405 = self.client.post("/api/health")
        self.assertEqual(resp_405.status_code, 405)
        self.assertEqual(resp_405.get_json(), {"error": "Method not allowed"})

        orig_db = api_module.DB_PATH
        try:
            api_module.DB_PATH = ROOT / "data" / "nonexistent_missing.db"
            resp_503 = self.client.get("/api/payments/methods")
            self.assertEqual(resp_503.status_code, 503)
            self.assertEqual(resp_503.get_json(), {"error": "Service data unavailable"})
            self.assertNotIn("Traceback", resp_503.get_data(as_text=True))
            self.assertNotIn("nonexistent_missing.db", resp_503.get_data(as_text=True))
        finally:
            api_module.DB_PATH = orig_db

    def test_sec06_bounded_pagination_and_timeouts(self) -> None:
        default_resp = self.client.get("/api/sql/srm_daily_balance")
        self.assertEqual(default_resp.status_code, 200)
        d = default_resp.get_json()
        self.assertEqual(d["limit"], api_module.DEFAULT_PAGE_LIMIT)
        self.assertEqual(d["offset"], 0)
        self.assertLessEqual(len(d["rows"]), api_module.DEFAULT_PAGE_LIMIT)
        self.assertGreater(d["total_rows"], api_module.DEFAULT_PAGE_LIMIT)
        self.assertTrue(d["has_more"])

        clamped_resp = self.client.get("/api/sql/srm_daily_balance?limit=999999")
        self.assertEqual(clamped_resp.status_code, 200)
        self.assertEqual(clamped_resp.get_json()["limit"], api_module.MAX_PAGE_LIMIT)

        paged_resp = self.client.get("/api/sql/srm_daily_balance?limit=5&offset=2")
        self.assertEqual(paged_resp.status_code, 200)
        p = paged_resp.get_json()
        self.assertEqual(len(p["rows"]), 5)
        self.assertEqual(p["offset"], 2)

        bad_resp = self.client.get("/api/sql/srm_daily_balance?limit=abc")
        self.assertEqual(bad_resp.status_code, 400)
        neg_resp = self.client.get("/api/sql/srm_daily_balance?offset=-1")
        self.assertEqual(neg_resp.status_code, 400)

        self.assertGreater(api_module.DB_TIMEOUT_SECONDS, 0)
        self.assertGreater(api_module.DB_BUSY_TIMEOUT_MS, 0)

    def test_sec07_gitignore_protects_secrets(self) -> None:
        for sample in (".env", ".env.local", "private.pem", "server.key", "credentials.json", "secrets/token.txt"):
            res = subprocess.run(
                ["git", "check-ignore", "-q", sample],
                cwd=str(ROOT),
                check=False,
            )
            self.assertEqual(res.returncode, 0, f"Expected Git to ignore {sample}")
        example_res = subprocess.run(
            ["git", "check-ignore", "-q", ".env.example"],
            cwd=str(ROOT),
            check=False,
        )
        self.assertNotEqual(example_res.returncode, 0, "Expected .env.example to stay trackable")


if __name__ == "__main__":
    unittest.main()
