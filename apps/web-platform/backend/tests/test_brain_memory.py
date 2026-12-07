import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app
from app.services.brain_memory import parse_teach_input, safe_soul_prefix, teach_brain_memory


class _FakeDB:
    def __init__(self, prefix: str = ""):
        self.prefix = prefix
        self.upserts = []
        self.notes = []

    def soul_build_system_prefix(self) -> str:
        return self.prefix

    def soul_upsert_context(self, key: str, value: str, description: str = "", updated_by: str = "user"):
        row = {"key": key, "value": value, "description": description, "updated_by": updated_by}
        self.upserts.append(row)
        return row

    def save_brain_note(self, note: dict, owner_id: str | None):
        self.notes.append((note, owner_id))


class _FakeCursor:
    def __init__(self, notes_rows=None, chunk_rows=None):
        self.notes_rows = notes_rows or []
        self.chunk_rows = chunk_rows or []
        self.last_sql = ""

    def execute(self, sql, params=None):
        self.last_sql = sql

    def fetchall(self):
        if "FROM notes" in self.last_sql:
            return self.notes_rows
        return self.chunk_rows

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class _FakeConn:
    def __init__(self, cursor):
        self._cursor = cursor

    def cursor(self):
        return self._cursor

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class _SemanticFakeDB(_FakeDB):
    def __init__(self, prefix: str, notes_rows):
        super().__init__(prefix=prefix)
        self._cursor = _FakeCursor(notes_rows=notes_rows)

    def connect(self):
        return _FakeConn(self._cursor)


class BrainMemoryTests(unittest.TestCase):
    def test_parse_teach_input_rules_and_notes(self):
        kv = parse_teach_input("/teach language_style = Concise Burmese + English")
        self.assertEqual(kv["target"], "rule")
        self.assertEqual(kv["key"], "language_style")
        self.assertEqual(kv["value"], "Concise Burmese + English")

        pref = parse_teach_input("မှတ်ထား: always include 3 concrete examples")
        self.assertEqual(pref["target"], "rule")
        self.assertIn("concrete examples", pref["value"])

        fact = parse_teach_input("remember: Distributed consensus uses Raft quorum math.")
        self.assertEqual(fact["target"], "note")
        self.assertIn("Raft quorum", fact["content"])

    def test_safe_soul_prefix_truncates_safely(self):
        db = _FakeDB(prefix="A" * 2000)
        self.assertEqual(len(safe_soul_prefix(db, max_chars=1500)), 1500)

    def test_teach_brain_memory_routes_to_soul_or_note(self):
        db = _FakeDB()
        rule_res = teach_brain_memory(db, "owner-1", text="/teach tone = analytical")
        self.assertEqual(rule_res["saved_as"], "rule")
        self.assertEqual(db.upserts[0]["key"], "tone")

        note_res = teach_brain_memory(db, "owner-1", text="Raft leader election requires majority votes")
        self.assertEqual(note_res["saved_as"], "note")
        self.assertEqual(len(db.notes), 1)
        self.assertEqual(db.notes[0][1], "owner-1")

    def test_semantic_query_injects_soul_prefix_and_notes(self):
        notes_rows = [
            {
                "id": "NOTE-1",
                "title": "Study Focus",
                "content": "Prioritize Raft quorum tradeoffs.",
                "note_type": "taught",
                "updated_at": "2026-12-06T00:00:00Z",
            }
        ]
        fake_db = _SemanticFakeDB("## COGNIX BRAIN SOUL\n- tone: direct", notes_rows)
        captured = {}

        async def _fake_complete(system_prompt: str, user_prompt: str) -> str:
            captured["system"] = system_prompt
            captured["user"] = user_prompt
            return "Synthesized answer from [note:NOTE-1]."

        import jwt as pyjwt
        secret = "test-secret-key-for-cognix-brain-tests-32b"
        token = pyjwt.encode({"sub": "owner-1", "exp": 4102444800}, secret, algorithm="HS256")
        headers = {"Authorization": f"Bearer {token}"}

        with (
            patch.dict(os.environ, {"COGNIX_AUTH_REQUIRED": "true", "COGNIX_DEV_MODE": "false", "COGNIX_JWT_SECRET": secret}, clear=False),
            patch("app.routers.brain_advanced.store.database", fake_db),
            patch("app.routers.brain_advanced.embedding_provider") as emb_mock,
            patch("app.routers.brain_advanced.llm_provider") as llm_mock,
        ):
            emb_mock.configured = False
            llm_mock.configured = True
            llm_mock.complete = _fake_complete
            client = TestClient(app)
            teach_resp = client.post("/brain/teach", json={"text": "/teach tone = direct"}, headers=headers)
            resp = client.post("/brain/query/semantic", json={"q": "Raft quorum", "limit": 5}, headers=headers)

        self.assertEqual(teach_resp.status_code, 201)
        self.assertEqual(teach_resp.json()["saved_as"], "rule")
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(body["soul_active"])
        self.assertEqual(body["citations"], ["NOTE-1"])
        self.assertIn("COGNIX BRAIN SOUL", captured["system"])
        self.assertIn("[note:NOTE-1]", captured["user"])


if __name__ == "__main__":
    unittest.main()
