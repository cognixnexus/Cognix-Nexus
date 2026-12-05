from datetime import datetime, timezone
import unittest
from unittest.mock import patch

from app.services.lease_runner import LeaseLostError, run_with_lease_heartbeat
from app.worker import _verify_qstash_request
from app.services.task_retry import (
    MAX_PROCESSING_RETRIES,
    retry_delay_seconds,
    retry_ready,
    task_is_runnable,
)


class WorkerRetryPolicyTests(unittest.TestCase):
    def test_retry_delay_is_exponential_and_capped(self):
        self.assertEqual(
            [retry_delay_seconds(count) for count in range(7)],
            [0, 5, 10, 20, 40, 80, 160],
        )
        self.assertEqual(retry_delay_seconds(MAX_PROCESSING_RETRIES + 2), 300)

    def test_retry_readiness_uses_injected_time_without_sleeping(self):
        task = {
            "status": "queued",
            "retry_count": 2,
            "updated_at": "2026-01-01T00:00:00+00:00",
        }
        start = datetime(2026, 1, 1, tzinfo=timezone.utc)
        self.assertFalse(retry_ready(task, start.replace(second=9)))
        self.assertTrue(retry_ready(task, start.replace(second=10)))
        self.assertTrue(retry_ready({**task, "status": "running"}, start))

    def test_terminal_and_review_tasks_are_not_runnable(self):
        task = {
            "status": "completed",
            "stage": "needs_review",
            "retry_count": 0,
            "updated_at": "2026-01-01T00:00:00+00:00",
        }
        self.assertFalse(task_is_runnable(task))
        self.assertFalse(task_is_runnable({**task, "status": "failed", "stage": "extracting"}))
        self.assertTrue(task_is_runnable({**task, "status": "running", "stage": "extracting"}))

    def test_lost_lease_stops_work_before_persistence(self):
        class ImmediateEvent:
            def __init__(self):
                self.value = False

            def set(self):
                self.value = True

            def is_set(self):
                return self.value

            def wait(self, _timeout):
                return self.value

        class ImmediateThread:
            def __init__(self, target, daemon):
                self.target = target

            def start(self):
                self.target()

            def join(self):
                return None

        persisted = []

        def work(lease_is_valid):
            if not lease_is_valid():
                raise LeaseLostError("lease lost before persistence")
            persisted.append(True)

        with (
            patch("app.services.lease_runner.threading.Thread", ImmediateThread),
            patch("app.services.lease_runner.threading.Event", ImmediateEvent),
        ):
            with self.assertRaises(LeaseLostError):
                run_with_lease_heartbeat(
                    "test_job",
                    "test-id",
                    lambda: False,
                    work,
                )
        self.assertEqual(persisted, [])


    def test_qstash_callback_verifies_current_and_next_signing_keys(self):
        import base64
        import hashlib
        import jwt
        import time

        body = b'{"task_id":"audit-probe"}'
        body_hash = base64.urlsafe_b64encode(hashlib.sha256(body).digest()).decode("ascii").rstrip("=")
        url = "https://cognix-core-worker-runtime.onrender.com/qstash/process"
        claims = {
            "iss": "Upstash",
            "sub": url,
            "exp": int(time.time()) + 300,
            "nbf": int(time.time()) - 1,
            "body": body_hash,
        }
        with patch.dict(
            "os.environ",
            {
                "QSTASH_CURRENT_SIGNING_KEY": "current-test-key",
                "QSTASH_NEXT_SIGNING_KEY": "next-test-key",
                "QSTASH_CALLBACK_URL": url,
            },
            clear=False,
        ):
            current_signature = jwt.encode(claims, "current-test-key", algorithm="HS256")
            next_signature = jwt.encode(claims, "next-test-key", algorithm="HS256")
            self.assertTrue(_verify_qstash_request(current_signature, body))
            self.assertTrue(_verify_qstash_request(next_signature, body))
            self.assertFalse(_verify_qstash_request(current_signature, body + b"!"))
            wrong_url_claims = {**claims, "sub": url + "/wrong"}
            wrong_url_signature = jwt.encode(wrong_url_claims, "current-test-key", algorithm="HS256")
            self.assertFalse(_verify_qstash_request(wrong_url_signature, body))


class WorkerEgressGuardTests(unittest.TestCase):
    def test_direct_query_database_skips_full_load_state(self):
        from app.store import Store

        class DirectDb:
            supports_direct_queries = True

            def ensure_schema(self):
                return None

            def load_state(self):
                raise AssertionError("load_state() must not be called in direct-query mode")

            def list_runnable_processing_tasks(self, limit=20):
                return []

            def list_pending_export_jobs(self, limit=20):
                return []

            def get_usage_counts(self):
                return {"processing_jobs": 2, "translation_requests": 1, "drive_exports": 0}

            def list_activity(self, limit=200):
                return [{"id": "ACT-1", "action": "test", "target": "SRC-1", "previous_state": "new", "new_state": "done", "timestamp": "2026-01-01T00:00:00+00:00"}]

        s = Store(database=DirectDb())
        s.initialize()
        s.refresh_if_needed()
        self.assertEqual(s.list_runnable_processing_tasks(), [])
        self.assertEqual(s.list_pending_export_jobs(), [])
        self.assertEqual(s.get_usage_counts()["processing_jobs"], 2)
        self.assertEqual(len(s.list_activity()), 1)

    def test_health_and_ready_skip_observability_events_insert(self):
        from fastapi.testclient import TestClient
        from app.main import app
        from app.store import store

        executed_sql = []

        class RecordingCursor:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def execute(self, sql, _params=None):
                executed_sql.append(sql)

            def fetchone(self):
                return (1,)

        class RecordingConn:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def cursor(self):
                return RecordingCursor()

            def commit(self):
                return None

        class RecordingDb:
            def connect(self):
                return RecordingConn()

            def ping(self):
                return True

        client = TestClient(app)
        with patch.object(store, "database", RecordingDb()):
            self.assertEqual(client.get("/health").status_code, 200)
            self.assertEqual(client.get("/ready").status_code, 200)

        self.assertFalse(any("observability_events" in stmt for stmt in executed_sql))

if __name__ == "__main__":
    unittest.main()
