"""
Live PostgreSQL 16 integration tests for Caliber Phase 4B-0 (Migration 004 security fixes).

Runs in GitHub Actions CI immediately after applying `004_auth_security_fixes.up.sql`.
Skipped cleanly when role URLs are not configured locally.
"""

from __future__ import annotations

import hashlib
import os
import secrets
import unittest
import uuid
from datetime import datetime, timedelta, timezone

ADMIN_URL = os.environ.get("CALIBER_TEST_ADMIN_URL", "").strip()
RUNTIME_URL = os.environ.get("CALIBER_TEST_RUNTIME_URL", "").strip()
VERIFIER_URL = os.environ.get("CALIBER_TEST_VERIFIER_URL", "").strip()
SESSION_URL = os.environ.get("CALIBER_TEST_SESSION_URL", "").strip()

ALL_URLS = (ADMIN_URL, RUNTIME_URL, VERIFIER_URL, SESSION_URL)
SKIP_REASON = "Migration 004 PostgreSQL role URLs not set."

DUMMY_ARGON2 = "$argon2id$v=19$m=19456,t=2,p=1$c29tZXNhbHR2YWx1ZQ$c29tZWhhc2h2YWx1ZWZvcnRlc3Rpbmdvbmx5MTIzNDU"
NEW_ARGON2 = "$argon2id$v=19$m=19456,t=2,p=1$bmV3c2FsdHZhbHVlMQ$bmV3aGFzaHZhbHVlZm9ydGVzdGluZ29ubHkxMjM0NTY"


def _sha256() -> bytes:
    return hashlib.sha256(secrets.token_bytes(32)).digest()


def _enc_payload() -> tuple[uuid.UUID, str, bytes, bytes, bytes]:
    return (uuid.uuid4(), "key-v1", b"ciphertext-blob-123456", secrets.token_bytes(12), secrets.token_bytes(32))


@unittest.skipUnless(all(ALL_URLS), SKIP_REASON)
class PostgresMigration004FixesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        import psycopg

        cls.psycopg = psycopg
        cls.admin = psycopg.connect(ADMIN_URL, autocommit=False)
        cls.runtime = psycopg.connect(RUNTIME_URL, autocommit=False)
        cls.verifier = psycopg.connect(VERIFIER_URL, autocommit=False)
        cls.session_issuer = psycopg.connect(SESSION_URL, autocommit=False)

    @classmethod
    def tearDownClass(cls) -> None:
        for conn in (cls.session_issuer, cls.verifier, cls.runtime, cls.admin):
            conn.close()

    def _register_verify_login(self, email: str) -> tuple[uuid.UUID, bytes, uuid.UUID]:
        ott_hash = _sha256()
        oid, kid, ct, nonce, epk = _enc_payload()
        with self.session_issuer.transaction():
            with self.session_issuer.cursor() as cur:
                cur.execute(
                    "SELECT auth_sec.register_user_with_token(%s, %s, %s, 3600, %s, %s, %s, %s, %s)",
                    (email, DUMMY_ARGON2, ott_hash, oid, kid, ct, nonce, epk),
                )
        with self.session_issuer.transaction():
            with self.session_issuer.cursor() as cur:
                cur.execute("SELECT auth_sec.verify_email_by_token(%s)", (ott_hash,))
                self.assertTrue(cur.fetchone()[0])
        with self.verifier.transaction():
            with self.verifier.cursor() as cur:
                cur.execute(
                    "SELECT user_id, mfa_enabled FROM auth_sec.lookup_for_login(%s)",
                    (email,),
                )
                uid, mfa_enabled = cur.fetchone()
                self.assertFalse(mfa_enabled)
        proof_hash = _sha256()
        with self.verifier.transaction():
            with self.verifier.cursor() as cur:
                cur.execute("SELECT auth_sec.record_verified_proof(%s, %s, 'login', NULL, 30)", (proof_hash, uid))
        sess_hash = _sha256()
        expires = datetime.now(timezone.utc) + timedelta(hours=24)
        with self.session_issuer.transaction():
            with self.session_issuer.cursor() as cur:
                cur.execute(
                    "SELECT session_id, csrf_version FROM auth_sec.create_session(%s, %s, %s, %s, %s, %s, NULL)",
                    (proof_hash, uid, sess_hash, expires, _sha256(), "Caliber-M004/1.0"),
                )
                sid, csrf_ver = cur.fetchone()
                self.assertEqual(csrf_ver, 1)
        return uid, sess_hash, sid

    def test_cross_user_revocation_blocked_and_same_user_rotation_works(self) -> None:
        uid_a, sess_a, _sid_a = self._register_verify_login(f"m4a-{uuid.uuid4().hex[:8]}@example.test")
        _uid_b, sess_b, _sid_b = self._register_verify_login(f"m4b-{uuid.uuid4().hex[:8]}@example.test")

        # User A attempts to revoke User B's session during login rotation
        proof_a = _sha256()
        new_sess_a = _sha256()
        expires = datetime.now(timezone.utc) + timedelta(hours=24)
        with self.verifier.transaction():
            with self.verifier.cursor() as cur:
                cur.execute("SELECT auth_sec.record_verified_proof(%s, %s, 'login', NULL, 30)", (proof_a, uid_a))
        with self.session_issuer.transaction():
            with self.session_issuer.cursor() as cur:
                cur.execute(
                    "SELECT session_id FROM auth_sec.create_session(%s, %s, %s, %s, NULL, NULL, %s)",
                    (proof_a, uid_a, new_sess_a, expires, sess_b),
                )
                self.assertIsNotNone(cur.fetchone())

        # User B's session MUST remain active
        with self.runtime.transaction():
            with self.runtime.cursor() as cur:
                cur.execute("SELECT user_id FROM auth_sec.get_my_profile(%s)", (sess_b,))
                self.assertIsNotNone(cur.fetchone())

        # Normal same-user session rotation MUST revoke User A's old session
        proof_a2 = _sha256()
        rotated_a = _sha256()
        with self.verifier.transaction():
            with self.verifier.cursor() as cur:
                cur.execute("SELECT auth_sec.record_verified_proof(%s, %s, 'login', NULL, 30)", (proof_a2, uid_a))
        with self.session_issuer.transaction():
            with self.session_issuer.cursor() as cur:
                cur.execute(
                    "SELECT session_id FROM auth_sec.create_session(%s, %s, %s, %s, NULL, NULL, %s)",
                    (proof_a2, uid_a, rotated_a, expires, sess_a),
                )
                self.assertIsNotNone(cur.fetchone())
        with self.runtime.transaction():
            with self.runtime.cursor() as cur:
                cur.execute("SELECT user_id FROM auth_sec.get_my_profile(%s)", (sess_a,))
                self.assertIsNone(cur.fetchone())
                cur.execute("SELECT user_id FROM auth_sec.get_my_profile(%s)", (rotated_a,))
                self.assertEqual(cur.fetchone()[0], uid_a)

    def test_mfa_enabled_account_blocked_from_password_only_session(self) -> None:
        email = f"mfa-{uuid.uuid4().hex[:8]}@example.test"
        uid, _sess, _sid = self._register_verify_login(email)
        with self.admin.transaction():
            with self.admin.cursor() as cur:
                cur.execute("UPDATE public.users SET mfa_enabled = TRUE WHERE id = %s", (uid,))

        with self.verifier.transaction():
            with self.verifier.cursor() as cur:
                cur.execute("SELECT mfa_enabled FROM auth_sec.lookup_for_login(%s)", (email,))
                self.assertTrue(cur.fetchone()[0])

        proof = _sha256()
        with self.verifier.transaction():
            with self.verifier.cursor() as cur:
                cur.execute("SELECT auth_sec.record_verified_proof(%s, %s, 'login', NULL, 30)", (proof, uid))
        with self.assertRaises(self.psycopg.errors.InsufficientPrivilege):
            with self.session_issuer.transaction():
                with self.session_issuer.cursor() as cur:
                    cur.execute(
                        "SELECT auth_sec.create_session(%s, %s, %s, %s, NULL, NULL, NULL)",
                        (proof, uid, _sha256(), datetime.now(timezone.utc) + timedelta(hours=1)),
                    )

    def test_expected_user_id_mismatch_rejected(self) -> None:
        uid_a, sess_a, sid_a = self._register_verify_login(f"binda-{uuid.uuid4().hex[:8]}@example.test")
        uid_b, _sess_b, _sid_b = self._register_verify_login(f"bindb-{uuid.uuid4().hex[:8]}@example.test")

        # Login proof bound to User A must NOT mint a session when expected_user_id is User B
        proof = _sha256()
        with self.verifier.transaction():
            with self.verifier.cursor() as cur:
                cur.execute("SELECT auth_sec.record_verified_proof(%s, %s, 'login', NULL, 30)", (proof, uid_a))
        with self.session_issuer.transaction():
            with self.session_issuer.cursor() as cur:
                cur.execute(
                    "SELECT session_id FROM auth_sec.create_session(%s, %s, %s, %s, NULL, NULL, NULL)",
                    (proof, uid_b, _sha256(), datetime.now(timezone.utc) + timedelta(hours=1)),
                )
                self.assertIsNone(cur.fetchone())

        # Delete proof bound to User A must NOT delete when expected_user_id is User B
        del_proof = _sha256()
        with self.verifier.transaction():
            with self.verifier.cursor() as cur:
                cur.execute(
                    "SELECT auth_sec.record_verified_proof(%s, %s, 'delete_account', %s, 30)",
                    (del_proof, uid_a, sid_a),
                )
        with self.session_issuer.transaction():
            with self.session_issuer.cursor() as cur:
                cur.execute("SELECT auth_sec.soft_delete_account_by_session(%s, %s, %s)", (sess_a, del_proof, uid_b))
                self.assertFalse(cur.fetchone()[0])

        # Matching expected_user_id deletes cleanly and logs atomic account.delete audit row
        with self.session_issuer.transaction():
            with self.session_issuer.cursor() as cur:
                cur.execute("SELECT auth_sec.soft_delete_account_by_session(%s, %s, %s)", (sess_a, del_proof, uid_a))
                self.assertTrue(cur.fetchone()[0])
        with self.admin.transaction():
            with self.admin.cursor() as cur:
                cur.execute(
                    "SELECT COUNT(*) FROM public.audit_logs WHERE actor_user_id = %s AND event_type = 'account.delete'",
                    (uid_a,),
                )
                self.assertEqual(cur.fetchone()[0], 1)

    def test_audit_metadata_recursion_nesting_and_allowlist(self) -> None:
        _uid, sess, _sid = self._register_verify_login(f"aud4-{uuid.uuid4().hex[:8]}@example.test")

        # Valid event-specific metadata passes
        with self.runtime.transaction():
            with self.runtime.cursor() as cur:
                cur.execute(
                    "SELECT auth_sec.append_audit_event(%s, 'test.event', 'dataset', NULL, 'success', %s::jsonb)",
                    (sess, '{"ok": true, "marker": "safe"}'),
                )

        bad_payloads = [
            '{"password": "x"}',
            '{"reason": {"nested": {"token": "abc"}}}',
            '{"reason": [{"secret": "xyz"}]}',
            '{"reason": {"a": {"b": {"c": {"d": {"e": 1}}}}}}',  # depth > 5
            '{"unknown_key": "value"}',
        ]
        for payload in bad_payloads:
            with self.assertRaises(self.psycopg.errors.InvalidParameterValue, msg=payload):
                with self.runtime.transaction():
                    with self.runtime.cursor() as cur:
                        cur.execute(
                            "SELECT auth_sec.append_audit_event(%s, 'test.event', NULL, NULL, 'success', %s::jsonb)",
                            (sess, payload),
                        )

        # Authenticated events reject NULL session hash
        for evt in ("auth.login", "auth.logout", "auth.csrf_rotate", "authz.role_denied"):
            with self.assertRaises(self.psycopg.errors.InvalidParameterValue, msg=evt):
                with self.runtime.transaction():
                    with self.runtime.cursor() as cur:
                        cur.execute(
                            "SELECT auth_sec.append_audit_event(NULL, %s, NULL, NULL, 'success', '{}'::jsonb)",
                            (evt,),
                        )

        # Internally emitted events cannot be fabricated via generic append_audit_event
        for evt in ("auth.password_reset_confirm", "account.delete"):
            for tok in (None, sess):
                with self.assertRaises(self.psycopg.errors.InvalidParameterValue, msg=f"{evt}:{tok is not None}"):
                    with self.runtime.transaction():
                        with self.runtime.cursor() as cur:
                            cur.execute(
                                "SELECT auth_sec.append_audit_event(%s, %s, NULL, NULL, 'success', '{}'::jsonb)",
                                (tok, evt),
                            )

        # Anonymous pre-auth events allow NULL session hash
        with self.verifier.transaction():
            with self.verifier.cursor() as cur:
                cur.execute(
                    "SELECT auth_sec.append_audit_event(NULL, 'auth.login_anomaly', NULL, NULL, 'failure', '{\"attempts\": 5}'::jsonb)"
                )

    def test_reset_password_invalidates_other_tokens_and_audits_atomically(self) -> None:
        email = f"rst-{uuid.uuid4().hex[:8]}@example.test"
        uid, sess, _sid = self._register_verify_login(email)
        tok1 = _sha256()
        tok2 = _sha256()
        oid1, kid1, ct1, n1, e1 = _enc_payload()
        oid2, kid2, ct2, n2, e2 = _enc_payload()

        with self.admin.transaction():
            with self.admin.cursor() as cur:
                cur.execute(
                    "INSERT INTO public.one_time_tokens (token_hash, user_id, purpose, expires_at) "
                    "VALUES (%s, %s, 'password_reset', now() + interval '20 minutes'), "
                    "(%s, %s, 'password_reset', now() + interval '20 minutes')",
                    (tok1, uid, tok2, uid),
                )

        # Use tok1 to reset password
        with self.session_issuer.transaction():
            with self.session_issuer.cursor() as cur:
                cur.execute("SELECT auth_sec.reset_password_by_token(%s, %s)", (tok1, NEW_ARGON2))
                self.assertTrue(cur.fetchone()[0])

        # tok2 MUST be invalidated immediately
        with self.session_issuer.transaction():
            with self.session_issuer.cursor() as cur:
                cur.execute("SELECT auth_sec.reset_password_by_token(%s, %s)", (tok2, DUMMY_ARGON2))
                self.assertFalse(cur.fetchone()[0])

        # Session revoked & atomic audit event recorded with resolved actor
        with self.runtime.transaction():
            with self.runtime.cursor() as cur:
                cur.execute("SELECT user_id FROM auth_sec.get_my_profile(%s)", (sess,))
                self.assertIsNone(cur.fetchone())
        with self.admin.transaction():
            with self.admin.cursor() as cur:
                cur.execute(
                    "SELECT COUNT(*) FROM public.audit_logs "
                    "WHERE actor_user_id = %s AND event_type = 'auth.password_reset_confirm'",
                    (uid,),
                )
                self.assertEqual(cur.fetchone()[0], 1)

    def test_m004_function_ownership_grants_and_search_path(self) -> None:
        with self.admin.transaction():
            with self.admin.cursor() as cur:
                cur.execute(
                    """
                    SELECT p.proname, pg_get_userbyid(p.proowner), p.prosecdef, p.proconfig,
                           has_function_privilege('public', p.oid, 'EXECUTE')
                    FROM pg_proc p
                    JOIN pg_namespace n ON n.oid = p.pronamespace
                    WHERE n.nspname = 'auth_sec'
                      AND p.proname IN (
                          'lookup_for_login', 'create_session',
                          'soft_delete_account_by_session', 'reset_password_by_token',
                          'append_audit_event'
                      )
                    """
                )
                rows = cur.fetchall()
                self.assertEqual(len(rows), 5)
                for proname, owner, secdef, proconfig, pub_exec in rows:
                    self.assertEqual(owner, "caliber_auth_definer", proname)
                    self.assertTrue(secdef, proname)
                    self.assertFalse(pub_exec, proname)
                    self.assertIn("search_path=pg_catalog, pg_temp", proconfig or [], proname)


if __name__ == "__main__":
    unittest.main()
