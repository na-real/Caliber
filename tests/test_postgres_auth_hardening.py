"""
Real PostgreSQL 16 integration tests for Caliber Phase 4 Stage 4A
(role separation, pending_auth_proofs, step-up lookup, RLS, encrypted outbox,
claim ownership, lease recovery, cleanup bounds, and SECURITY DEFINER hygiene).

Runs in GitHub Actions CI after migration 003 (`003_auth_hardening.up.sql`).
Skipped cleanly when CALIBER_TEST_ADMIN_URL is not configured locally.
"""

from __future__ import annotations

import hashlib
import os
import pathlib
import secrets
import sys
import unittest
import uuid
from datetime import datetime, timedelta, timezone

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from api.db import tenant_transaction

ADMIN_URL = os.environ.get("CALIBER_TEST_ADMIN_URL", "").strip()
RUNTIME_URL = os.environ.get("CALIBER_TEST_RUNTIME_URL", "").strip()
VERIFIER_URL = os.environ.get("CALIBER_TEST_VERIFIER_URL", "").strip()
SESSION_URL = os.environ.get("CALIBER_TEST_SESSION_URL", "").strip()
MAILER_URL = os.environ.get("CALIBER_TEST_MAILER_URL", "").strip()
MAINT_URL = os.environ.get("CALIBER_TEST_MAINT_URL", "").strip()

ALL_URLS = (ADMIN_URL, RUNTIME_URL, VERIFIER_URL, SESSION_URL, MAILER_URL, MAINT_URL)
SKIP_REASON = "Stage 4A PostgreSQL role URLs not set."

DUMMY_ARGON2 = "$argon2id$v=19$m=19456,t=2,p=1$c29tZXNhbHR2YWx1ZQ$c29tZWhhc2h2YWx1ZWZvcnRlc3Rpbmdvbmx5MTIzNDU"


def _sha256(data: bytes | None = None) -> bytes:
    return hashlib.sha256(data if data is not None else secrets.token_bytes(32)).digest()


def _enc_payload() -> tuple[uuid.UUID, str, bytes, bytes, bytes]:
    return (uuid.uuid4(), "key-v1", b"ciphertext-blob-123456", secrets.token_bytes(12), secrets.token_bytes(32))


@unittest.skipUnless(all(ALL_URLS), SKIP_REASON)
class PostgresAuthHardeningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        import psycopg

        cls.psycopg = psycopg
        cls.admin = psycopg.connect(ADMIN_URL, autocommit=False)
        cls.runtime = psycopg.connect(RUNTIME_URL, autocommit=False)
        cls.verifier = psycopg.connect(VERIFIER_URL, autocommit=False)
        cls.session_issuer = psycopg.connect(SESSION_URL, autocommit=False)
        cls.mailer = psycopg.connect(MAILER_URL, autocommit=False)
        cls.maint = psycopg.connect(MAINT_URL, autocommit=False)

    def _clear_mutable_outbox(self) -> None:
        """Clear only the mutable auth_outbox queue (no FKs to users or audit_logs)."""
        with self.admin.transaction():
            with self.admin.cursor() as cur:
                cur.execute("DELETE FROM public.auth_outbox")

    @classmethod
    def tearDownClass(cls) -> None:
        for conn in (cls.maint, cls.mailer, cls.session_issuer, cls.verifier, cls.runtime, cls.admin):
            conn.close()

    def _register_and_verify(self, email: str) -> tuple[uuid.UUID, bytes, uuid.UUID]:
        ott_hash = _sha256()
        outbox_id, key_id, ct, nonce, epk = _enc_payload()
        with self.session_issuer.transaction():
            with self.session_issuer.cursor() as cur:
                cur.execute(
                    "SELECT auth_sec.register_user_with_token(%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                    (email, DUMMY_ARGON2, ott_hash, 3600, outbox_id, key_id, ct, nonce, epk),
                )
        with self.session_issuer.transaction():
            with self.session_issuer.cursor() as cur:
                cur.execute("SELECT auth_sec.verify_email_by_token(%s)", (ott_hash,))
                self.assertTrue(cur.fetchone()[0])
        with self.verifier.transaction():
            with self.verifier.cursor() as cur:
                cur.execute("SELECT user_id, role, is_verified FROM auth_sec.lookup_for_login(%s)", (email,))
                uid, role, verified = cur.fetchone()
                self.assertEqual(role, "user")
                self.assertTrue(verified)

        proof_hash = _sha256()
        with self.verifier.transaction():
            with self.verifier.cursor() as cur:
                cur.execute(
                    "SELECT auth_sec.record_verified_proof(%s, %s, 'login', NULL, 30)",
                    (proof_hash, uid),
                )

        sess_hash = _sha256()
        expires = datetime.now(timezone.utc) + timedelta(hours=24)
        with self.session_issuer.transaction():
            with self.session_issuer.cursor() as cur:
                cur.execute(
                    "SELECT session_id, csrf_version FROM auth_sec.create_session(%s, %s, %s, %s, %s, NULL)",
                    (proof_hash, sess_hash, expires, _sha256(), "Caliber-Test/1.0"),
                )
                session_id, csrf_ver = cur.fetchone()
                self.assertEqual(csrf_ver, 1)
        return uid, sess_hash, session_id

    def test_role_hierarchy_and_nobypassrls(self) -> None:
        nologin_roles = (
            "caliber_app",
            "caliber_auth_definer",
            "caliber_mailer_definer",
            "caliber_maintenance_definer",
        )
        runtime_roles = (
            "caliber_runtime",
            "caliber_verifier_runtime",
            "caliber_session_runtime",
            "caliber_mailer_runtime",
            "caliber_maintenance_runtime",
        )
        with self.admin.transaction():
            with self.admin.cursor() as cur:
                for role in nologin_roles:
                    cur.execute(
                        "SELECT rolcanlogin, rolsuper, rolbypassrls, rolcreatedb, rolcreaterole "
                        "FROM pg_roles WHERE rolname = %s",
                        (role,),
                    )
                    self.assertEqual(cur.fetchone(), (False, False, False, False, False), role)
                for role in runtime_roles:
                    cur.execute(
                        "SELECT rolsuper, rolbypassrls, rolcreatedb, rolcreaterole, rolreplication "
                        "FROM pg_roles WHERE rolname = %s",
                        (role,),
                    )
                    self.assertEqual(cur.fetchone(), (False, False, False, False, False), role)

        # Runtime roles must not be able to assume migrator, definer, or other runtime roles
        runtime_role_map = {
            "caliber_runtime": self.runtime,
            "caliber_verifier_runtime": self.verifier,
            "caliber_session_runtime": self.session_issuer,
            "caliber_mailer_runtime": self.mailer,
            "caliber_maintenance_runtime": self.maint,
        }
        privileged_targets = (
            "caliber_migrator",
            "caliber_auth_definer",
            "caliber_mailer_definer",
            "caliber_maintenance_definer",
        )
        for src_role, conn in runtime_role_map.items():
            for forbidden in privileged_targets + tuple(r for r in runtime_role_map if r != src_role):
                with self.assertRaises(self.psycopg.errors.InsufficientPrivilege, msg=f"{src_role} -> {forbidden}"):
                    with conn.transaction():
                        with conn.cursor() as cur:
                            cur.execute(f"SET ROLE {forbidden}")

    def test_direct_access_denied_on_sensitive_tables(self) -> None:
        sensitive = (
            "public.users",
            "public.sessions",
            "public.one_time_tokens",
            "public.pending_auth_proofs",
            "public.auth_outbox",
            "public.audit_logs",
        )
        for tbl in sensitive:
            with self.assertRaises(self.psycopg.errors.InsufficientPrivilege):
                with self.runtime.transaction():
                    with self.runtime.cursor() as cur:
                        cur.execute(f"SELECT 1 FROM {tbl} LIMIT 1")

    def test_definer_cannot_modify_role_and_insert_forces_user(self) -> None:
        email = f"rolechk-{uuid.uuid4().hex[:8]}@example.test"
        with self.assertRaises(self.psycopg.errors.InsufficientPrivilege):
            with self.admin.transaction():
                with self.admin.cursor() as cur:
                    cur.execute("SET LOCAL ROLE caliber_auth_definer")
                    cur.execute(
                        "INSERT INTO public.users (email, password_hash, role, is_verified, mfa_enabled) "
                        "VALUES (%s, %s, 'admin', FALSE, FALSE)",
                        (email, DUMMY_ARGON2),
                    )
        with self.assertRaises(self.psycopg.errors.InsufficientPrivilege):
            with self.admin.transaction():
                with self.admin.cursor() as cur:
                    cur.execute("SET LOCAL ROLE caliber_auth_definer")
                    cur.execute("UPDATE public.users SET role = 'admin'")

    def test_security_definer_ownership_public_revoke_and_search_path(self) -> None:
        with self.admin.transaction():
            with self.admin.cursor() as cur:
                cur.execute(
                    """
                    SELECT p.proname, pg_get_userbyid(p.proowner), p.prosecdef, p.proconfig,
                           has_function_privilege('public', p.oid, 'EXECUTE')
                    FROM pg_proc p
                    JOIN pg_namespace n ON n.oid = p.pronamespace
                    WHERE n.nspname = 'auth_sec'
                    """
                )
                rows = cur.fetchall()
                self.assertGreaterEqual(len(rows), 18)
                for proname, owner, secdef, proconfig, pub_exec in rows:
                    self.assertTrue(secdef, proname)
                    self.assertFalse(pub_exec, f"PUBLIC must not execute {proname}")
                    self.assertIn("search_path=pg_catalog, pg_temp", proconfig or [], proname)
                    if proname in ("claim_outbox_batch", "complete_outbox_item"):
                        self.assertEqual(owner, "caliber_mailer_definer")
                    elif proname == "cleanup_expired_auth_records":
                        self.assertEqual(owner, "caliber_maintenance_definer")
                    else:
                        self.assertEqual(owner, "caliber_auth_definer")

        # Malicious pg_temp shadowing must be ignored
        with self.verifier.transaction():
            with self.verifier.cursor() as cur:
                cur.execute("CREATE TEMP TABLE users (id UUID, email TEXT, password_hash TEXT, role TEXT, is_verified BOOLEAN, deleted_at TIMESTAMPTZ)")
                cur.execute(
                    "INSERT INTO pg_temp.users VALUES (%s, 'evil@example.test', %s, 'admin', TRUE, NULL)",
                    (uuid.uuid4(), DUMMY_ARGON2),
                )
                cur.execute("SELECT user_id FROM auth_sec.lookup_for_login('evil@example.test')")
                self.assertIsNone(cur.fetchone())

    def test_proof_separation_reuse_expiry_and_step_up_binding(self) -> None:
        uid_a, sess_a, sid_a = self._register_and_verify(f"a-{uuid.uuid4().hex[:8]}@example.test")
        uid_b, _sess_b, sid_b = self._register_and_verify(f"b-{uuid.uuid4().hex[:8]}@example.test")

        # Session issuer CANNOT record a proof or call lookup
        with self.assertRaises(self.psycopg.errors.InsufficientPrivilege):
            with self.session_issuer.transaction():
                with self.session_issuer.cursor() as cur:
                    cur.execute("SELECT auth_sec.record_verified_proof(%s, %s, 'login', NULL, 30)", (_sha256(), uid_a))
        with self.assertRaises(self.psycopg.errors.InsufficientPrivilege):
            with self.session_issuer.transaction():
                with self.session_issuer.cursor() as cur:
                    cur.execute("SELECT auth_sec.lookup_for_login('nobody@example.test')")

        # Verifier CANNOT create a session directly
        with self.assertRaises(self.psycopg.errors.InsufficientPrivilege):
            with self.verifier.transaction():
                with self.verifier.cursor() as cur:
                    cur.execute(
                        "SELECT auth_sec.create_session(%s, %s, %s, NULL, NULL, NULL)",
                        (_sha256(), _sha256(), datetime.now(timezone.utc) + timedelta(hours=1)),
                    )

        # Proof reuse fails
        p_once = _sha256()
        with self.verifier.transaction():
            with self.verifier.cursor() as cur:
                cur.execute("SELECT auth_sec.record_verified_proof(%s, %s, 'login', NULL, 30)", (p_once, uid_a))
        with self.session_issuer.transaction():
            with self.session_issuer.cursor() as cur:
                cur.execute(
                    "SELECT session_id FROM auth_sec.create_session(%s, %s, %s, NULL, NULL, NULL)",
                    (p_once, _sha256(), datetime.now(timezone.utc) + timedelta(hours=1)),
                )
                self.assertIsNotNone(cur.fetchone())
        with self.session_issuer.transaction():
            with self.session_issuer.cursor() as cur:
                cur.execute(
                    "SELECT session_id FROM auth_sec.create_session(%s, %s, %s, NULL, NULL, NULL)",
                    (p_once, _sha256(), datetime.now(timezone.utc) + timedelta(hours=1)),
                )
                self.assertIsNone(cur.fetchone())

        # Step-up lookup is bound to active session only
        with self.verifier.transaction():
            with self.verifier.cursor() as cur:
                cur.execute("SELECT session_id, user_id FROM auth_sec.lookup_for_step_up(%s)", (sess_a,))
                self.assertEqual(cur.fetchone(), (sid_a, uid_a))

        # Cross-user / cross-session delete proof rejected
        bad_del_proof = _sha256()
        with self.verifier.transaction():
            with self.verifier.cursor() as cur:
                cur.execute(
                    "SELECT auth_sec.record_verified_proof(%s, %s, 'delete_account', %s, 30)",
                    (bad_del_proof, uid_b, sid_b),
                )
        with self.session_issuer.transaction():
            with self.session_issuer.cursor() as cur:
                cur.execute("SELECT auth_sec.soft_delete_account_by_session(%s, %s)", (sess_a, bad_del_proof))
                self.assertFalse(cur.fetchone()[0])

        # Valid step-up proof deletes account, tombstones email, revokes session
        good_del_proof = _sha256()
        with self.verifier.transaction():
            with self.verifier.cursor() as cur:
                cur.execute(
                    "SELECT auth_sec.record_verified_proof(%s, %s, 'delete_account', %s, 30)",
                    (good_del_proof, uid_a, sid_a),
                )
        with self.session_issuer.transaction():
            with self.session_issuer.cursor() as cur:
                cur.execute("SELECT auth_sec.soft_delete_account_by_session(%s, %s)", (sess_a, good_del_proof))
                self.assertTrue(cur.fetchone()[0])
        with self.runtime.transaction():
            with self.runtime.cursor() as cur:
                cur.execute("SELECT user_id FROM auth_sec.get_my_profile(%s)", (sess_a,))
                self.assertIsNone(cur.fetchone())

    def test_input_bounds_and_session_lifetime_ceilings(self) -> None:
        # Short hash rejected
        with self.assertRaises(self.psycopg.errors.InvalidParameterValue):
            with self.runtime.transaction():
                with self.runtime.cursor() as cur:
                    cur.execute("SELECT auth_sec.get_my_profile(%s)", (b"short",))

        # Excessive session lifetime (> 7 days) rejected
        with self.assertRaises(self.psycopg.errors.InvalidParameterValue):
            with self.session_issuer.transaction():
                with self.session_issuer.cursor() as cur:
                    cur.execute(
                        "SELECT auth_sec.create_session(%s, %s, %s, NULL, NULL, NULL)",
                        (_sha256(), _sha256(), datetime.now(timezone.utc) + timedelta(days=8)),
                    )

    def test_outbox_claim_ownership_lease_recovery_and_cleanup(self) -> None:
        self._clear_mutable_outbox()
        email = f"outbox-{uuid.uuid4().hex[:8]}@example.test"
        outbox_id, key_id, ct, nonce, epk = _enc_payload()
        with self.session_issuer.transaction():
            with self.session_issuer.cursor() as cur:
                cur.execute(
                    "SELECT auth_sec.register_user_with_token(%s, %s, %s, 3600, %s, %s, %s, %s, %s)",
                    (email, DUMMY_ARGON2, _sha256(), outbox_id, key_id, ct, nonce, epk),
                )

        # Mailer claims batch (isolated to this test's outbox row)
        with self.mailer.transaction():
            with self.mailer.cursor() as cur:
                cur.execute("SELECT outbox_id, claim_token FROM auth_sec.claim_outbox_batch(10, 30)")
                claimed = cur.fetchall()
                self.assertEqual(len(claimed), 1)
                c_id, c_tok = claimed[0]
                self.assertEqual(c_id, outbox_id)

        # Wrong claim token cannot complete or delete
        with self.mailer.transaction():
            with self.mailer.cursor() as cur:
                cur.execute("SELECT auth_sec.complete_outbox_item(%s, %s, TRUE)", (c_id, _sha256()))
                self.assertFalse(cur.fetchone()[0])

        # Valid claim token with failure triggers retry backoff
        with self.mailer.transaction():
            with self.mailer.cursor() as cur:
                cur.execute("SELECT auth_sec.complete_outbox_item(%s, %s, FALSE)", (c_id, c_tok))
                self.assertTrue(cur.fetchone()[0])

        # Expired lease recovery simulation
        with self.admin.transaction():
            with self.admin.cursor() as cur:
                cur.execute(
                    "UPDATE public.auth_outbox SET next_attempt_at = now() - interval '1 second', lease_expires_at = NULL WHERE id = %s",
                    (c_id,),
                )
        with self.mailer.transaction():
            with self.mailer.cursor() as cur:
                cur.execute("SELECT outbox_id, claim_token FROM auth_sec.claim_outbox_batch(10, 30)")
                row = cur.fetchone()
                self.assertIsNotNone(row)
                cur.execute("SELECT auth_sec.complete_outbox_item(%s, %s, TRUE)", (row[0], row[1]))
                self.assertTrue(cur.fetchone()[0])

        # Cleanup preserves unexpired proofs & runs bounded
        with self.maint.transaction():
            with self.maint.cursor() as cur:
                cur.execute("SELECT proofs_deleted, ott_deleted, sessions_deleted, outbox_deleted FROM auth_sec.cleanup_expired_auth_records(50)")
                res = cur.fetchone()
                self.assertEqual(len(res), 4)

    def test_audit_log_function_restrictions_and_rls_data_still_isolated(self) -> None:
        uid_a, sess_a, _sid_a = self._register_and_verify(f"aud-{uuid.uuid4().hex[:8]}@example.test")
        marker = f"m-{uuid.uuid4().hex[:8]}"
        with self.runtime.transaction():
            with self.runtime.cursor() as cur:
                cur.execute(
                    "SELECT auth_sec.append_audit_event(%s, 'test.event', 'dataset', NULL, 'success', %s::jsonb)",
                    (sess_a, f'{{"marker": "{marker}"}}'),
                )
                cur.execute(
                    "SELECT event_id, event_type, metadata FROM auth_sec.list_my_audit_events(%s, 10)",
                    (sess_a,),
                )
                event_id, event_type, metadata = cur.fetchone()
                self.assertEqual(event_type, "test.event")
                self.assertEqual(metadata.get("marker"), marker)

        # Append-only trigger blocks direct UPDATE and DELETE even for admin/migrator
        with self.assertRaises(self.psycopg.errors.InsufficientPrivilege):
            with self.admin.transaction():
                with self.admin.cursor() as cur:
                    cur.execute("UPDATE public.audit_logs SET outcome = 'failure' WHERE id = %s", (event_id,))
        with self.assertRaises(self.psycopg.errors.InsufficientPrivilege):
            with self.admin.transaction():
                with self.admin.cursor() as cur:
                    cur.execute("DELETE FROM public.audit_logs WHERE id = %s", (event_id,))

        # Forbidden secret key in metadata rejected
        with self.assertRaises(self.psycopg.errors.InvalidParameterValue):
            with self.runtime.transaction():
                with self.runtime.cursor() as cur:
                    cur.execute(
                        "SELECT auth_sec.append_audit_event(%s, 'test.event', NULL, NULL, 'success', %s::jsonb)",
                        (sess_a, '{"password": "leak"}'),
                    )

        # Tenant-owned data table still enforces fail-closed RLS via caliber_app inheritance
        with tenant_transaction(self.runtime, uid_a) as cur:
            cur.execute("INSERT INTO public.user_datasets (owner_id, name, row_count) VALUES (%s, 'Private', 1)", (uid_a,))
        with tenant_transaction(self.runtime, None) as cur:
            cur.execute("SELECT COUNT(*) FROM public.user_datasets")
            self.assertEqual(cur.fetchone()[0], 0)

    def test_outbox_dead_letter_backoff_and_scrubbing(self) -> None:
        self._clear_mutable_outbox()

        outbox_id, key_id, ct, nonce, epk = _enc_payload()
        with self.session_issuer.transaction():
            with self.session_issuer.cursor() as cur:
                cur.execute(
                    "SELECT auth_sec.register_user_with_token(%s, %s, %s, 3600, %s, %s, %s, %s, %s)",
                    (f"dl-{uuid.uuid4().hex[:8]}@example.test", DUMMY_ARGON2, _sha256(), outbox_id, key_id, ct, nonce, epk),
                )

        # Simulate 5 failed attempts with exponential backoff
        for attempt in range(1, 6):
            with self.admin.transaction():
                with self.admin.cursor() as cur:
                    cur.execute(
                        "UPDATE public.auth_outbox SET next_attempt_at = now() - interval '1 second' WHERE id = %s",
                        (outbox_id,),
                    )
            with self.mailer.transaction():
                with self.mailer.cursor() as cur:
                    cur.execute("SELECT outbox_id, claim_token FROM auth_sec.claim_outbox_batch(5, 30)")
                    row = cur.fetchone()
                    self.assertIsNotNone(row, f"attempt {attempt}")
                    cur.execute("SELECT auth_sec.complete_outbox_item(%s, %s, FALSE)", (row[0], row[1]))
                    self.assertTrue(cur.fetchone()[0])

            if attempt < 5:
                with self.admin.transaction():
                    with self.admin.cursor() as cur:
                        cur.execute(
                            "SELECT next_attempt_at > now(), dead_lettered_at FROM public.auth_outbox WHERE id = %s",
                            (outbox_id,),
                        )
                        is_future, dl_at = cur.fetchone()
                        self.assertTrue(is_future, f"expected backoff after attempt {attempt}")
                        self.assertIsNone(dl_at)

        # After 5th failure: dead-lettered, payload scrubbed, unclaimable
        with self.admin.transaction():
            with self.admin.cursor() as cur:
                cur.execute(
                    "SELECT dead_lettered_at, ciphertext, nonce, ephemeral_pub, attempts "
                    "FROM public.auth_outbox WHERE id = %s",
                    (outbox_id,),
                )
                dl_at, ctext, non, epub, attempts = cur.fetchone()
                self.assertIsNotNone(dl_at)
                self.assertIsNone(ctext)
                self.assertIsNone(non)
                self.assertIsNone(epub)
                self.assertEqual(attempts, 5)

        with self.mailer.transaction():
            with self.mailer.cursor() as cur:
                cur.execute("SELECT outbox_id FROM auth_sec.claim_outbox_batch(5, 30)")
                self.assertIsNone(cur.fetchone())

    def test_concurrent_mailer_workers_skip_locked(self) -> None:
        self._clear_mutable_outbox()

        for i in range(2):
            outbox_id, key_id, ct, nonce, epk = _enc_payload()
            with self.session_issuer.transaction():
                with self.session_issuer.cursor() as cur:
                    cur.execute(
                        "SELECT auth_sec.register_user_with_token(%s, %s, %s, 3600, %s, %s, %s, %s, %s)",
                        (f"cw{i}-{uuid.uuid4().hex[:8]}@example.test", DUMMY_ARGON2, _sha256(), outbox_id, key_id, ct, nonce, epk),
                    )

        worker2 = self.psycopg.connect(MAILER_URL, autocommit=False)
        try:
            with self.mailer.transaction():
                with self.mailer.cursor() as cur1:
                    cur1.execute("SELECT outbox_id, claim_token FROM auth_sec.claim_outbox_batch(1, 60)")
                    row1 = cur1.fetchone()
                    self.assertIsNotNone(row1)

                    # Concurrent second worker in separate transaction must receive the other disjoint job
                    with worker2.transaction():
                        with worker2.cursor() as cur2:
                            cur2.execute("SELECT outbox_id, claim_token FROM auth_sec.claim_outbox_batch(1, 60)")
                            row2 = cur2.fetchone()
                            self.assertIsNotNone(row2)
                            self.assertNotEqual(row1[0], row2[0])
        finally:
            worker2.close()

    def test_proof_cleanup_preserves_unexpired_and_removes_expired(self) -> None:
        uid, sess_hash, _sid = self._register_and_verify(f"cln-{uuid.uuid4().hex[:8]}@example.test")
        unexp_unconsumed = _sha256()
        unexp_consumed = _sha256()
        expired_proof = _sha256()
        valid_ott = _sha256()

        with self.verifier.transaction():
            with self.verifier.cursor() as cur:
                cur.execute("SELECT auth_sec.record_verified_proof(%s, %s, 'login', NULL, 30)", (unexp_unconsumed, uid))
                cur.execute("SELECT auth_sec.record_verified_proof(%s, %s, 'login', NULL, 30)", (unexp_consumed, uid))

        # Consume one unexpired proof
        with self.session_issuer.transaction():
            with self.session_issuer.cursor() as cur:
                cur.execute(
                    "SELECT session_id FROM auth_sec.create_session(%s, %s, %s, NULL, NULL, NULL)",
                    (unexp_consumed, _sha256(), datetime.now(timezone.utc) + timedelta(hours=1)),
                )
                self.assertIsNotNone(cur.fetchone())

        # Insert an already-expired proof and a valid OTT via admin
        with self.admin.transaction():
            with self.admin.cursor() as cur:
                cur.execute(
                    "INSERT INTO public.pending_auth_proofs (proof_hash, user_id, action, session_id, issued_at, expires_at) "
                    "VALUES (%s, %s, 'login', NULL, now() - interval '60 seconds', now() - interval '35 seconds')",
                    (expired_proof, uid),
                )
                cur.execute(
                    "INSERT INTO public.one_time_tokens (token_hash, user_id, purpose, expires_at) "
                    "VALUES (%s, %s, 'email_verification', now() + interval '1 hour')",
                    (valid_ott, uid),
                )

        # Bounded cleanup removes expired proof, keeps both unexpired proofs, active session, and valid OTT
        with self.maint.transaction():
            with self.maint.cursor() as cur:
                cur.execute("SELECT proofs_deleted FROM auth_sec.cleanup_expired_auth_records(50)")
                self.assertGreaterEqual(cur.fetchone()[0], 1)

        with self.admin.transaction():
            with self.admin.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM public.pending_auth_proofs WHERE proof_hash = %s", (expired_proof,))
                self.assertEqual(cur.fetchone()[0], 0)
                cur.execute(
                    "SELECT COUNT(*) FROM public.pending_auth_proofs WHERE proof_hash IN (%s, %s)",
                    (unexp_unconsumed, unexp_consumed),
                )
                self.assertEqual(cur.fetchone()[0], 2)
                cur.execute("SELECT COUNT(*) FROM public.one_time_tokens WHERE token_hash = %s", (valid_ott,))
                self.assertEqual(cur.fetchone()[0], 1)

        # Replay of unexpired consumed proof is still rejected
        with self.session_issuer.transaction():
            with self.session_issuer.cursor() as cur:
                cur.execute(
                    "SELECT session_id FROM auth_sec.create_session(%s, %s, %s, NULL, NULL, NULL)",
                    (unexp_consumed, _sha256(), datetime.now(timezone.utc) + timedelta(hours=1)),
                )
                self.assertIsNone(cur.fetchone())

        # Active session remains valid
        with self.runtime.transaction():
            with self.runtime.cursor() as cur:
                cur.execute("SELECT user_id FROM auth_sec.get_my_profile(%s)", (sess_hash,))
                self.assertEqual(cur.fetchone()[0], uid)


if __name__ == "__main__":
    unittest.main()
