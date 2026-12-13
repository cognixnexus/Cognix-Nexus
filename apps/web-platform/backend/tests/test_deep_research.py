import unittest
from unittest.mock import patch

from app.routers import deep_research


class DeepResearchResponseTests(unittest.IsolatedAsyncioTestCase):
    async def test_fallback_is_never_described_as_verified_research(self):
        with patch.object(deep_research.urllib.request, "urlopen", side_effect=OSError("offline")):
            result = await deep_research.live_fact_search("safe research query")

        self.assertEqual(result.status, "fallback_no_live_sources")
        self.assertEqual(result.sources[0].source, "Cognix fallback suggestion")
        self.assertNotIn("verified", result.summary_english.lower())
        self.assertIn("do not treat this fallback", " ".join(result.key_takeaways).lower())

    async def test_live_result_is_labelled_as_material_for_manual_review(self):
        class Response:
            def read(self):
                return b'{"Heading":"Example","AbstractText":"Live material","AbstractURL":"https://example.test","AbstractSource":"Example"}'

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

        with patch.object(deep_research.urllib.request, "urlopen", return_value=Response()):
            result = await deep_research.live_fact_search("safe research query")

        self.assertEqual(result.status, "live_sources_found")
        self.assertIn("manual review", result.summary_english.lower())
        self.assertIn("not a fact-check", " ".join(result.key_takeaways).lower())


if __name__ == "__main__":
    unittest.main()
