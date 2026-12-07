from contextlib import contextmanager
from datetime import datetime, timezone
import unittest
from unittest.mock import patch

from app.persistence import Database


class _FakeCursor:
    def __init__(self, queries):
        self.queries = queries
        self._last = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, sql, params=None):
        self.queries.append((sql, params))
        upper = sql.upper()
        t2 = datetime(2026, 1, 2, tzinfo=timezone.utc)
        t1 = datetime(2026, 1, 1, tzinfo=timezone.utc)
        if "FROM SOURCES" in upper:
            self._last = [
                {
                    "id": "src-2",
                    "url": "https://example.com/2",
                    "status": "approved",
                    "processing_stage": "approved",
                    "created_at": t2,
                    "updated_at": t2,
                    "owner_id": "owner-1",
                },
                {
                    "id": "src-1",
                    "url": "https://example.com/1",
                    "status": "approved",
                    "processing_stage": "approved",
                    "created_at": t1,
                    "updated_at": t1,
                    "owner_id": "owner-1",
                },
            ]
        elif "FROM CLAIMS" in upper:
            self._last = [
                {
                    "id": "c-2",
                    "source_id": "src-1",
                    "claim_text": "Claim 2",
                    "confidence": "high",
                    "verification_state": "verified",
                    "created_at": t2,
                },
                {
                    "id": "c-1",
                    "source_id": "src-1",
                    "claim_text": "Claim 1",
                    "confidence": "medium",
                    "verification_state": "verified",
                    "created_at": t1,
                },
            ]
        elif "FROM ACTIVITY_EVENTS" in upper:
            self._last = [
                {"id": "ev-2", "action": "create", "target": "src-2", "created_at": t2},
                {"id": "ev-1", "action": "create", "target": "src-1", "created_at": t1},
            ]
        else:
            self._last = []

    def fetchall(self):
        return self._last


class _FakeConn:
    def __init__(self, queries):
        self.queries = queries

    def cursor(self):
        return _FakeCursor(self.queries)


class LoadStateBoundsTests(unittest.TestCase):
    def test_load_state_bounds_all_queries_and_preserves_order(self):
        db = Database.__new__(Database)
        queries = []

        @contextmanager
        def _fake_connect():
            yield _FakeConn(queries)

        db.connect = _fake_connect
        with patch.dict("os.environ", {"COGNIX_LOAD_STATE_LIMIT": "123", "COGNIX_LOAD_STATE_CLAIMS_LIMIT": "456"}):
            state = db.load_state()

        self.assertEqual(len(queries), 7)
        for sql, params in queries:
            self.assertIn("LIMIT %s", sql)
            self.assertIsNotNone(params)

        self.assertEqual(list(state["sources"].keys()), ["src-1", "src-2"])
        self.assertEqual([c["id"] for c in state["sources"]["src-1"]["claims"]], ["c-1", "c-2"])
        self.assertEqual([a["id"] for a in state["activity"]], ["ev-2", "ev-1"])
