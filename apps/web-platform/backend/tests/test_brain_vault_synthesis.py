import asyncio
import unittest
from unittest.mock import AsyncMock, Mock, patch

from starlette.requests import Request

from app.routers import brain_vault


def _request() -> Request:
    return Request({"type": "http", "method": "GET", "path": "/brain/query", "headers": []})


class BrainVaultSynthesisTests(unittest.TestCase):
    def test_library_chat_and_query_use_llm_when_configured(self):
        fake_books = [
            {
                "id": "b1",
                "title": "Distributed Consensus",
                "author": "A. Writer",
                "category": "Systems",
                "chapters": [
                    {"id": "c1", "chunks": [{"id": "chk1", "content": "Raft uses leader election and quorum logs."}]}
                ],
            }
        ]
        complete_mock = AsyncMock(return_value="Raft ensures safety via leader election and majority quorums [Distributed Consensus].")
        with patch.object(brain_vault, "owner_for_request", return_value="owner-1"), \
             patch.object(brain_vault.store, "database", None), \
             patch.object(brain_vault.store, "list_brain_books_for_owner", return_value=fake_books), \
             patch.object(brain_vault, "fetch_relevant_notes", return_value=[]), \
             patch.object(brain_vault, "safe_soul_prefix", return_value="[Soul]\n"), \
             patch.object(type(brain_vault.llm_provider), "configured", new_callable=lambda: property(lambda self: True)), \
             patch.object(brain_vault.llm_provider, "complete", complete_mock), \
             patch.object(brain_vault.llm_provider, "last_provider", "gemini"):
            q_res = asyncio.run(brain_vault.query_brain("Raft quorum", _request(), limit=5))
            c_res = asyncio.run(brain_vault.chat_with_library(brain_vault.LibraryChatRequest(query="Raft quorum"), _request()))

        self.assertEqual(q_res["mode"], "evidence_search")
        self.assertEqual(q_res["ai_provider"], "gemini")
        self.assertIn("majority quorums", q_res["answer"])
        self.assertEqual(c_res["ai_provider"], "gemini")
        self.assertEqual(c_res["excerpts_used"], 1)
        self.assertIn("majority quorums", c_res["synthesis"])
        self.assertEqual(complete_mock.call_count, 2)


if __name__ == "__main__":
    unittest.main()
