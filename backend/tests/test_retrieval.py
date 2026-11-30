"""Unit and integration tests for the FinLens AI Phase 1 retrieval engine."""

from __future__ import annotations

import json
import math
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Optional

import numpy as np

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.retrieval import (  # noqa: E402
    DEFAULT_EMBEDDING_DIM,
    DEFAULT_MAX_SEQ_LENGTH,
    SAMPLE_COLLECTION_NAME,
    BM25Retriever,
    HybridRetriever,
    MiniLMEmbeddingProvider,
    QdrantVectorStore,
    ScoredChunk,
    analyze_company_query,
    close_qdrant_clients,
    identify_companies,
    load_chunks,
    load_sample_chunks,
    passage_point_id,
    reciprocal_rank_fusion,
    split_chunk_for_embedding,
    strip_company_mentions,
    tokenize_financial_text,
)
from app.schemas import DocumentChunk  # noqa: E402


def _make_chunk(
    chunk_id: str,
    company_id: str = "hcltech",
    company: str = "HCLTech",
    pdf_page: int = 1,
    printed_page: Optional[str] = None,
    section: Optional[str] = None,
    text: str = "Sample financial report text.",
) -> DocumentChunk:
    return DocumentChunk(
        chunk_id=chunk_id,
        company_id=company_id,  # type: ignore[arg-type]
        company=company,
        report_title=f"{company} Integrated Annual Report 2025-26",
        fiscal_year="2025-26",
        pdf_page=pdf_page,
        printed_page=printed_page,
        section=section,
        text=text,
    )


class _BrokenSemanticStore:
    """Stub semantic retriever that raises an error to verify BM25 fallback."""

    def retrieve_with_scores(self, query: str, top_k: int = 10, company_ids=None):
        raise RuntimeError("Simulated Qdrant failure")


class TestDocumentLoader(unittest.TestCase):
    """Tests for JSONL loading, schema validation, and duplicate detection."""

    def test_load_sample_chunks_preserves_metadata(self) -> None:
        chunks = load_sample_chunks()
        self.assertEqual(len(chunks), 149)
        self.assertEqual({c.company_id for c in chunks}, {"techm", "hcltech", "wipro"})

        by_id = {c.chunk_id: c for c in chunks}
        self.assertIn("techm_p001_c01", by_id)
        first = by_id["techm_p001_c01"]
        self.assertEqual(first.company, "Tech Mahindra")
        self.assertEqual(first.fiscal_year, "2025-26")
        self.assertEqual(first.report_title, "Integrated Annual Report 2025-26")
        self.assertEqual(first.pdf_page, 1)
        self.assertIsNone(first.printed_page)

        # Verify at least some records preserve non-null printed_page / section
        self.assertTrue(any(c.printed_page is not None for c in chunks))
        self.assertTrue(any(c.section is not None for c in chunks))

    def test_missing_and_malformed_files_raise_clear_errors(self) -> None:
        with self.assertRaises(FileNotFoundError):
            load_chunks(Path("data/processed/does_not_exist.jsonl"))

        with tempfile.TemporaryDirectory() as tmpdir:
            bad_json = Path(tmpdir) / "bad.jsonl"
            bad_json.write_text("{not valid json\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                load_chunks(bad_json)

            bad_schema = Path(tmpdir) / "bad_schema.jsonl"
            bad_schema.write_text(
                json.dumps({"chunk_id": "c1", "company_id": "unknown"}) + "\n",
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                load_chunks(bad_schema)

    def test_duplicate_chunk_id_detection(self) -> None:
        rec = _make_chunk("dup_p001_c01").model_dump()
        with tempfile.TemporaryDirectory() as tmpdir:
            dup_path = Path(tmpdir) / "dup.jsonl"
            dup_path.write_text(
                json.dumps(rec) + "\n" + json.dumps(rec) + "\n",
                encoding="utf-8",
            )
            with self.assertRaises(ValueError) as ctx:
                load_chunks(dup_path)
            self.assertIn("Duplicate chunk_id", str(ctx.exception))


class TestCompanyIdentification(unittest.TestCase):
    """Tests for company alias recognition and comparative query parsing."""

    def test_company_aliases_case_insensitive_and_boundaries(self) -> None:
        self.assertEqual(
            identify_companies("What is Tech Mahindra Limited's AI revenue?"),
            ["techm"],
        )
        self.assertEqual(identify_companies("What did techm say about FY26?"), ["techm"])
        self.assertEqual(
            identify_companies("What is HCLTech's operating margin?"),
            ["hcltech"],
        )
        self.assertEqual(
            identify_companies("How did HCL Technologies perform vs hcl tech?"),
            ["hcltech"],
        )
        self.assertEqual(
            identify_companies("What did HCL announce for GenAI?"),
            ["hcltech"],
        )
        self.assertEqual(
            identify_companies("Compare Wipro Limited and TechM on attrition."),
            ["wipro", "techm"],
        )
        self.assertEqual(
            identify_companies("Compare HCLTech, Wipro, and Tech Mahindra."),
            ["hcltech", "wipro", "techm"],
        )
        self.assertEqual(
            identify_companies("What are the key enterprise AI trends?"),
            [],
        )
        # Word boundary prevents matching substrings inside unrelated words
        self.assertEqual(identify_companies("Technical architecture overview"), [])

    def test_all_three_companies_comparative_phrase(self) -> None:
        for query in (
            "Compare employee attrition across all three companies.",
            "What workforce training initiatives are described in the annual reports?",
            "How do AI investments compare across all companies?",
            "Summarize sustainability goals across the annual reports.",
            "Compare the three companies on operating margins.",
            "Which company has the highest operating margin?",
        ):
            analysis = analyze_company_query(query)
            self.assertEqual(analysis.explicit_companies, [], query)
            self.assertEqual(
                analysis.target_companies,
                ["techm", "hcltech", "wipro"],
                query,
            )
            self.assertTrue(analysis.is_comparative, query)

        # Single-company question mentioning "annual report" stays isolated
        single = analyze_company_query(
            "What revenue does HCLTech report in the annual reports?"
        )
        self.assertEqual(single.explicit_companies, ["hcltech"])
        self.assertEqual(single.target_companies, ["hcltech"])
        self.assertFalse(single.is_comparative)

        # Two-company comparison stays scoped to those two companies
        two = analyze_company_query("Compare HCLTech and Wipro in the annual reports.")
        self.assertEqual(two.explicit_companies, ["hcltech", "wipro"])
        self.assertEqual(two.target_companies, ["hcltech", "wipro"])
        self.assertTrue(two.is_comparative)

        # Generic query without multi-company phrasing stays un-scoped (full corpus)
        generic = analyze_company_query("What is EBITDA margin performance in FY26?")
        self.assertEqual(generic.explicit_companies, [])
        self.assertIsNone(generic.target_companies)
        self.assertFalse(generic.is_comparative)

    def test_strip_company_mentions_preserves_topic_and_fallback(self) -> None:
        self.assertEqual(
            strip_company_mentions("What is HCLTech's annual revenue?"),
            "What is annual revenue?",
        )
        self.assertEqual(
            strip_company_mentions("Compare the AI strategies of HCLTech and Wipro."),
            "Compare the AI strategies of and",
        )
        self.assertEqual(strip_company_mentions("HCLTech"), "HCLTech")


class TestBM25AndRankFusion(unittest.TestCase):
    """Tests for financial tokenization, BM25 retrieval, and RRF."""

    def test_financial_tokenization_preserves_key_terms(self) -> None:
        tokens = tokenize_financial_text(
            "HCLTech's FY26 EBITDA, EBIT, PAT, EPS, AI, and GenAI growth in 2025-26."
        )
        for expected in ("hcltech", "fy26", "ebitda", "ebit", "pat", "eps", "ai", "genai", "2025-26"):
            self.assertIn(expected, tokens)

    def test_bm25_retrieval_company_filtering_and_zero_relevance_exclusion(self) -> None:
        chunks = [
            _make_chunk(
                "hcl_1",
                company_id="hcltech",
                company="HCLTech",
                pdf_page=10,
                text="HCLTech EBITDA margin reached 21.5% in FY26 with strong GenAI adoption.",
            ),
            _make_chunk(
                "wipro_1",
                company_id="wipro",
                company="Wipro",
                pdf_page=20,
                text="Wipro ai360 strategy accelerated GenAI and cloud transformation in 2025-26.",
            ),
            _make_chunk(
                "techm_1",
                company_id="techm",
                company="Tech Mahindra",
                pdf_page=30,
                text="Tech Mahindra reported PAT and EPS improvements during FY26.",
            ),
        ]
        bm25 = BM25Retriever(chunks)

        hcl_results = bm25.retrieve_with_scores(
            "What is HCLTech's EBITDA margin?",
            top_k=5,
            company_ids=["hcltech"],
        )
        self.assertEqual(len(hcl_results), 1)
        self.assertEqual(hcl_results[0].chunk.chunk_id, "hcl_1")
        self.assertGreater(hcl_results[0].score, 0.0)

        no_match = bm25.retrieve_with_scores("quantum cryptography satellite", top_k=5)
        self.assertEqual(no_match, [])

    def test_reciprocal_rank_fusion_and_deduplication(self) -> None:
        c1 = _make_chunk("c1", pdf_page=1)
        c2 = _make_chunk("c2", pdf_page=2)
        c3 = _make_chunk("c3", pdf_page=3)

        bm25_list = [
            ScoredChunk(chunk=c1, score=5.0, rank=1, source="bm25"),
            ScoredChunk(chunk=c2, score=3.0, rank=2, source="bm25"),
        ]
        sem_list = [
            ScoredChunk(chunk=c2, score=0.85, rank=1, source="semantic"),
            ScoredChunk(chunk=c3, score=0.72, rank=2, source="semantic"),
            # Duplicate c2 with lower score should not double-count inside same list
            ScoredChunk(chunk=c2, score=0.60, rank=3, source="semantic"),
        ]

        fused = reciprocal_rank_fusion(
            {"bm25": bm25_list, "semantic": sem_list},
            k=60,
            top_k=5,
        )
        self.assertEqual([item.chunk.chunk_id for item in fused], ["c2", "c1", "c3"])
        self.assertAlmostEqual(fused[0].rrf_score, (1.0 / 62.0) + (1.0 / 61.0))
        self.assertEqual(fused[0].bm25_rank, 2)
        self.assertEqual(fused[0].semantic_rank, 1)


class TestEmbeddingsAndQdrantSampleCorpus(unittest.TestCase):
    """Integration tests using all-MiniLM-L6-v2, Qdrant local persistent mode, and sample_chunks.jsonl."""

    embedder: MiniLMEmbeddingProvider
    sample_chunks: list[DocumentChunk]

    @classmethod
    def setUpClass(cls) -> None:
        cls.sample_chunks = load_sample_chunks()
        cls.embedder = MiniLMEmbeddingProvider(batch_size=32, local_files_only=True)

    def test_embedding_dimension_normalization_and_passage_splitting(self) -> None:
        self.assertEqual(self.embedder.dimension, DEFAULT_EMBEDDING_DIM)
        self.assertEqual(self.embedder.max_seq_length, DEFAULT_MAX_SEQ_LENGTH)

        vecs, elapsed = self.embedder.embed_numpy(
            ["HCLTech annual revenue", "Wipro AI initiatives"]
        )
        self.assertEqual(vecs.shape, (2, 384))
        self.assertEqual(vecs.dtype, np.float32)
        self.assertGreaterEqual(elapsed, 0.0)
        for row in vecs:
            self.assertTrue(math.isclose(float(np.linalg.norm(row)), 1.0, rel_tol=1e-4))

        # Construct a long chunk exceeding 256 tokens and confirm lossless bounded splitting
        long_text = "\n".join(
            f"Paragraph {i}: Wipro enterprise GenAI platform delivers measurable productivity gains in FY26."
            for i in range(40)
        )
        long_chunk = _make_chunk(
            "wipro_long_c01",
            company_id="wipro",
            company="Wipro",
            pdf_page=42,
            printed_page="40",
            section="Technology Strategy",
            text=long_text,
        )
        self.assertGreater(self.embedder.count_tokens(long_text), 256)
        passages = split_chunk_for_embedding(
            long_chunk,
            self.embedder.count_tokens,
            max_seq_length=self.embedder.max_seq_length,
            overlap_tokens=32,
        )
        self.assertGreater(len(passages), 1)
        for p in passages:
            self.assertEqual(p.parent_chunk_id, "wipro_long_c01")
            self.assertEqual(p.chunk.pdf_page, 42)
            self.assertEqual(p.chunk.printed_page, "40")
            self.assertEqual(p.chunk.section, "Technology Strategy")
            self.assertLessEqual(self.embedder.count_tokens(p.text), 256)
        # Ensure end of original text was not truncated
        self.assertIn("Paragraph 39:", passages[-1].text)

    def test_qdrant_indexing_reuse_rebuild_and_deduplication(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            qdrant_dir = Path(tmpdir) / "qdrant"
            try:
                store = QdrantVectorStore(
                    embedding_provider=self.embedder,
                    collection_name=SAMPLE_COLLECTION_NAME,
                    storage_path=qdrant_dir,
                )
                first_report = store.ensure_indexed(self.sample_chunks)
                self.assertFalse(first_report.reused)
                self.assertEqual(first_report.chunk_count, 149)
                self.assertGreaterEqual(first_report.passage_count, 149)
                self.assertEqual(first_report.vector_count, first_report.passage_count)
                self.assertEqual(first_report.vector_dim, 384)
                self.assertEqual(first_report.distance, "COSINE")

                # Reusing the index on identical corpus must skip re-embedding and avoid duplicates
                second_report = store.ensure_indexed(self.sample_chunks)
                self.assertTrue(second_report.reused)
                self.assertEqual(second_report.embedding_time_seconds, 0.0)
                self.assertEqual(store.count_vectors(), first_report.vector_count)

                # Deterministic UUIDs remain consistent
                self.assertEqual(
                    passage_point_id("techm_p001_c01__p00"),
                    passage_point_id("techm_p001_c01__p00"),
                )

                # Semantic search preserves metadata and filters by company
                sem_hcl = store.retrieve_with_scores(
                    "annual revenue",
                    top_k=5,
                    company_ids=["hcltech"],
                )
                self.assertGreater(len(sem_hcl), 0)
                self.assertTrue(all(r.chunk.company_id == "hcltech" for r in sem_hcl))
                self.assertEqual(
                    len({r.chunk.chunk_id for r in sem_hcl}),
                    len(sem_hcl),
                )

                # Corpus change triggers clean rebuild rather than duplicate insertion
                modified = list(self.sample_chunks[:10])
                rebuild_report = store.ensure_indexed(modified)
                self.assertFalse(rebuild_report.reused)
                self.assertEqual(rebuild_report.chunk_count, 10)
                self.assertEqual(store.count_vectors(), rebuild_report.vector_count)
            finally:
                close_qdrant_clients(qdrant_dir)

    def test_hybrid_retriever_sample_queries_comparative_and_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            qdrant_dir = Path(tmpdir) / "qdrant"
            try:
                bm25 = BM25Retriever(self.sample_chunks)
                store = QdrantVectorStore(
                    embedding_provider=self.embedder,
                    collection_name=SAMPLE_COLLECTION_NAME,
                    storage_path=qdrant_dir,
                )
                store.ensure_indexed(self.sample_chunks)

                hybrid = HybridRetriever(
                    bm25_retriever=bm25,
                    semantic_retriever=store,
                    bm25_top_k=10,
                    semantic_top_k=10,
                    rrf_k=60,
                )

                # 1. Single-company queries
                for query, expected_cid in (
                    ("What is HCLTech's annual revenue?", "hcltech"),
                    ("What are Wipro's AI initiatives?", "wipro"),
                    ("What are Tech Mahindra's key business risks?", "techm"),
                ):
                    res = hybrid.retrieve_with_details(query, top_k=6)
                    self.assertFalse(res.used_fallback)
                    self.assertEqual(res.effective_companies, [expected_cid])
                    self.assertGreater(len(res.chunks), 0)
                    self.assertTrue(
                        all(c.company_id == expected_cid for c in res.chunks),
                        f"Expected only {expected_cid} for {query!r}",
                    )
                    self.assertEqual(
                        len({c.chunk_id for c in res.chunks}),
                        len(res.chunks),
                    )
                    for chunk in res.chunks:
                        self.assertGreaterEqual(chunk.pdf_page, 1)
                        self.assertEqual(chunk.fiscal_year, "2025-26")

                # 2. Two-company comparison must retrieve balanced evidence from both
                two_comp = hybrid.retrieve_with_details(
                    "Compare the AI strategies of HCLTech and Wipro.",
                    top_k=6,
                )
                self.assertTrue(two_comp.is_comparative)
                self.assertEqual(two_comp.effective_companies, ["hcltech", "wipro"])
                counts_two = {
                    cid: sum(1 for c in two_comp.chunks if c.company_id == cid)
                    for cid in ("hcltech", "wipro")
                }
                self.assertEqual(counts_two["hcltech"], 3)
                self.assertEqual(counts_two["wipro"], 3)

                # 3. Three-company comparison across all three companies
                three_comp = hybrid.retrieve_with_details(
                    "Compare employee attrition across all three companies.",
                    top_k=6,
                )
                self.assertTrue(three_comp.is_comparative)
                self.assertEqual(
                    three_comp.effective_companies,
                    ["techm", "hcltech", "wipro"],
                )
                self.assertEqual(
                    {c.company_id for c in three_comp.chunks},
                    {"techm", "hcltech", "wipro"},
                )

                # 4. BM25 fallback when semantic fails
                fallback_retriever = HybridRetriever(
                    bm25_retriever=bm25,
                    semantic_retriever=_BrokenSemanticStore(),  # type: ignore[arg-type]
                )
                fb_res = fallback_retriever.retrieve_with_details(
                    "What are Wipro's AI initiatives?",
                    top_k=5,
                )
                self.assertTrue(fb_res.used_fallback)
                self.assertIn("RuntimeError", fb_res.fallback_reason or "")
                self.assertGreater(len(fb_res.chunks), 0)
                self.assertTrue(all(c.company_id == "wipro" for c in fb_res.chunks))
            finally:
                close_qdrant_clients(qdrant_dir)


if __name__ == "__main__":
    unittest.main()
