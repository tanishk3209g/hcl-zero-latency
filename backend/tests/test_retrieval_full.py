"""Full-corpus retrieval integration and index-reuse tests for FinLens AI."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.retrieval import (  # noqa: E402
    DEFAULT_CHUNKS_PATH,
    FULL_COLLECTION_NAME,
    SAMPLE_COLLECTION_NAME,
    BM25Retriever,
    HybridRetriever,
    MiniLMEmbeddingProvider,
    QdrantVectorStore,
    close_qdrant_clients,
    load_chunks,
    load_sample_chunks,
)


class TestFullCorpusRetrieval(unittest.TestCase):
    """Verify full-corpus Qdrant indexing, reuse, company filtering, and hybrid queries."""

    @classmethod
    def setUpClass(cls) -> None:
        chunks_file = REPO_ROOT / DEFAULT_CHUNKS_PATH
        if not chunks_file.is_file():
            raise unittest.SkipTest(f"{chunks_file} not found")
        cls.full_chunks = load_chunks(corpus="full")
        cls.sample_chunks = load_sample_chunks()
        cls.embedder = MiniLMEmbeddingProvider(batch_size=64, local_files_only=True)
        cls.bm25 = BM25Retriever(cls.full_chunks)
        cls.store = QdrantVectorStore(
            embedding_provider=cls.embedder,
            collection_name=FULL_COLLECTION_NAME,
        )
        cls.index_report = cls.store.ensure_indexed(cls.full_chunks)
        cls.hybrid = HybridRetriever(
            bm25_retriever=cls.bm25,
            semantic_retriever=cls.store,
            bm25_top_k=10,
            semantic_top_k=10,
            rrf_k=60,
        )

    @classmethod
    def tearDownClass(cls) -> None:
        close_qdrant_clients()

    def test_full_corpus_counts_and_index_reuse(self) -> None:
        self.assertEqual(len(self.full_chunks), 5047)
        counts = {
            cid: sum(1 for c in self.full_chunks if c.company_id == cid)
            for cid in ("techm", "hcltech", "wipro")
        }
        self.assertEqual(counts, {"techm": 1902, "hcltech": 1487, "wipro": 1658})
        self.assertGreater(self.index_report.passage_count, 5047)
        self.assertEqual(
            self.index_report.vector_count,
            self.index_report.passage_count,
        )

        # Second ensure_indexed call must reuse the existing persistent index
        reuse_report = self.store.ensure_indexed(self.full_chunks)
        self.assertTrue(reuse_report.reused)
        self.assertEqual(reuse_report.vector_count, self.index_report.vector_count)

    def test_sample_and_full_collections_are_isolated(self) -> None:
        sample_store = QdrantVectorStore(
            embedding_provider=self.embedder,
            collection_name=SAMPLE_COLLECTION_NAME,
        )
        sample_report = sample_store.ensure_indexed(self.sample_chunks)
        self.assertEqual(sample_report.chunk_count, 149)
        self.assertNotEqual(sample_store.collection_name, self.store.collection_name)
        self.assertLess(sample_store.count_vectors(), self.store.count_vectors())

    def test_representative_full_corpus_queries(self) -> None:
        single_company_queries = [
            ("What is HCLTech's annual revenue?", "hcltech"),
            ("What are Wipro's AI initiatives?", "wipro"),
            ("What are Tech Mahindra's key business risks?", "techm"),
        ]
        for query, expected_company in single_company_queries:
            res = self.hybrid.retrieve_with_details(query, top_k=6)
            self.assertFalse(res.used_fallback)
            self.assertEqual(res.effective_companies, [expected_company])
            self.assertGreater(len(res.chunks), 0)
            self.assertTrue(
                all(c.company_id == expected_company for c in res.chunks),
                f"Company leakage detected for {query!r}",
            )
            self.assertEqual(
                len({c.chunk_id for c in res.chunks}),
                len(res.chunks),
            )
            for chunk in res.chunks:
                self.assertGreaterEqual(chunk.pdf_page, 1)
                self.assertEqual(chunk.fiscal_year, "2025-26")

        # Two-company comparison
        res_two = self.hybrid.retrieve_with_details(
            "Compare the AI strategies of HCLTech and Wipro.",
            top_k=6,
        )
        self.assertTrue(res_two.is_comparative)
        self.assertEqual(res_two.effective_companies, ["hcltech", "wipro"])
        self.assertEqual(
            sum(1 for c in res_two.chunks if c.company_id == "hcltech"),
            3,
        )
        self.assertEqual(
            sum(1 for c in res_two.chunks if c.company_id == "wipro"),
            3,
        )

        # Three-company comparison
        res_three = self.hybrid.retrieve_with_details(
            "Compare employee attrition across all three companies.",
            top_k=6,
        )
        self.assertTrue(res_three.is_comparative)
        self.assertEqual(
            res_three.effective_companies,
            ["techm", "hcltech", "wipro"],
        )
        for cid in ("techm", "hcltech", "wipro"):
            self.assertEqual(
                sum(1 for c in res_three.chunks if c.company_id == cid),
                2,
            )

        # Implicit multi-company query retrieves balanced 2 chunks per company at top_k=6
        res_implicit = self.hybrid.retrieve_with_details(
            "What workforce training initiatives are described in the annual reports?",
            top_k=6,
        )
        self.assertTrue(res_implicit.is_comparative)
        self.assertEqual(
            res_implicit.effective_companies,
            ["techm", "hcltech", "wipro"],
        )
        for cid in ("techm", "hcltech", "wipro"):
            self.assertEqual(
                sum(1 for c in res_implicit.chunks if c.company_id == cid),
                2,
            )

        # General query without company name or multi-company cue searches full corpus
        res_general = self.hybrid.retrieve_with_details(
            "What is the outlook for generative AI in FY26?",
            top_k=6,
        )
        self.assertFalse(res_general.is_comparative)
        self.assertIsNone(res_general.effective_companies)
        self.assertGreater(len(res_general.chunks), 0)


if __name__ == "__main__":
    unittest.main()
