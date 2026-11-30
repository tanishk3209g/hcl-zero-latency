"""Full-corpus RAG end-to-end tests using the persisted 5,047-chunk Qdrant index."""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.generation import (  # noqa: E402
    FinLensRAGEngine,
    GeminiProvider,
    load_repo_dotenv,
)
from app.retrieval import (  # noqa: E402
    DEFAULT_CHUNKS_PATH,
    HybridRetriever,
    close_qdrant_clients,
)
from app.schemas import AskResponse, NOT_FOUND_ANSWER  # noqa: E402


class TestFullCorpusRAGEndToEnd(unittest.TestCase):
    """End-to-end checks on the full 5,047-chunk corpus (retrieval + extractive + optional live Gemini)."""

    retriever: HybridRetriever

    @classmethod
    def setUpClass(cls) -> None:
        chunks_file = REPO_ROOT / DEFAULT_CHUNKS_PATH
        if not chunks_file.is_file():
            raise unittest.SkipTest(f"{chunks_file} not found")
        cls.retriever, _ = HybridRetriever.from_corpus(corpus="full")

    @classmethod
    def tearDownClass(cls) -> None:
        close_qdrant_clients()

    def test_unanswerable_queries_strict_refusal(self) -> None:
        engine = FinLensRAGEngine(
            retriever=self.retriever,
            llm_provider=None,
            allow_extractive_fallback=True,
        )
        for query, expected_missing in (
            ("What is Wipro's stock price today?", ["wipro"]),
            ("What will HCLTech's revenue be in 2035?", ["hcltech"]),
            ("What is the current temperature in Mumbai?", []),
        ):
            resp = engine.answer_question(query)
            self.assertIsInstance(resp, AskResponse)
            self.assertEqual(resp.status, "not_found")
            self.assertEqual(resp.answer, NOT_FOUND_ANSWER)
            self.assertEqual(resp.citations, [])
            self.assertEqual(resp.missing_companies, expected_missing)

    def test_answerable_queries_full_corpus_extractive_fallback_and_citations(self) -> None:
        engine = FinLensRAGEngine(
            retriever=self.retriever,
            llm_provider=None,
            allow_extractive_fallback=True,
        )
        queries = (
            ("What AI initiatives does Wipro describe?", {"wipro"}),
            ("What are Tech Mahindra's key business risks?", {"techm"}),
            ("Compare the AI strategies of HCLTech and Wipro.", {"hcltech", "wipro"}),
            ("What workforce training initiatives are described in the annual reports?", None),
        )
        for query, expected_companies in queries:
            resp = engine.answer_question(query)
            self.assertIsInstance(resp, AskResponse)
            self.assertIn(resp.status, ("answered", "partially_answered"))
            self.assertGreater(len(resp.citations), 0)
            self.assertTrue(resp.answer.startswith("Extractive fallback"))
            for cit in resp.citations:
                self.assertGreaterEqual(cit.pdf_page, 1)
                self.assertEqual(
                    cit.pdf_url,
                    f"/api/reports/{cit.company_id}#page={cit.pdf_page}",
                )
            if expected_companies is not None:
                self.assertTrue(
                    {c.company_id for c in resp.citations}.issubset(expected_companies)
                )

    def test_live_gemini_end_to_end_when_configured(self) -> None:
        load_repo_dotenv()
        if not os.environ.get("GEMINI_API_KEY") or not os.environ.get("GEMINI_MODEL"):
            self.skipTest("GEMINI_API_KEY / GEMINI_MODEL not configured; skipping live Gemini E2E.")

        provider = GeminiProvider(verify_model=True)
        engine = FinLensRAGEngine(
            retriever=self.retriever,
            llm_provider=provider,
            allow_extractive_fallback=False,
        )
        resp = engine.answer_question("What AI initiatives does Wipro describe?")
        self.assertEqual(resp.status, "answered")
        self.assertFalse(resp.answer.startswith("Extractive fallback"))
        self.assertIsNotNone(engine.last_run_metrics)
        self.assertFalse(engine.last_run_metrics.used_extractive_fallback)  # type: ignore[union-attr]
        self.assertIsNotNone(engine.last_validation_report)
        self.assertGreater(len(resp.citations), 0)
        self.assertTrue(all(c.company_id == "wipro" for c in resp.citations))


if __name__ == "__main__":
    unittest.main()
