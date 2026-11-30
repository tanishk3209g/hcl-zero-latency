"""Hybrid sparse (BM25) + dense (MiniLM/Qdrant) retriever with RRF and fallback."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Optional, Sequence

from app.schemas import CompanyId, DocumentChunk

from .bm25_retriever import BM25Retriever, ScoredChunk
from .company_filter import analyze_company_query, strip_company_mentions
from .document_loader import load_chunks
from .embedding_provider import DEFAULT_BATCH_SIZE, MiniLMEmbeddingProvider
from .qdrant_store import (
    IndexBuildReport,
    QdrantVectorStore,
    collection_name_for_corpus,
)
from .rank_fusion import DEFAULT_RRF_K, FusedChunk, reciprocal_rank_fusion

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class HybridRetrievalResult:
    """Detailed retrieval output containing ranked DocumentChunks and debug telemetry."""

    query: str
    chunks: list[DocumentChunk]
    scored_chunks: list[FusedChunk]
    detected_companies: list[CompanyId]
    effective_companies: Optional[list[CompanyId]]
    is_comparative: bool
    used_fallback: bool
    fallback_reason: Optional[str]
    bm25_latency_ms: float
    semantic_latency_ms: float
    total_latency_ms: float


class HybridRetriever:
    """Hybrid retriever combining BM25Okapi and Qdrant cosine search via RRF."""

    def __init__(
        self,
        bm25_retriever: BM25Retriever,
        semantic_retriever: Optional[QdrantVectorStore] = None,
        *,
        bm25_top_k: int = 10,
        semantic_top_k: int = 10,
        rrf_k: int = DEFAULT_RRF_K,
        allow_bm25_fallback: bool = True,
        semantic_unavailable_reason: Optional[str] = None,
    ) -> None:
        if bm25_top_k <= 0 or semantic_top_k <= 0:
            raise ValueError("bm25_top_k and semantic_top_k must be positive.")
        if rrf_k <= 0:
            raise ValueError(f"rrf_k must be positive, got {rrf_k}")

        self.bm25_retriever = bm25_retriever
        self.semantic_retriever = semantic_retriever
        self.bm25_top_k = bm25_top_k
        self.semantic_top_k = semantic_top_k
        self.rrf_k = rrf_k
        self.allow_bm25_fallback = allow_bm25_fallback
        self._semantic_unavailable_reason = semantic_unavailable_reason
        self.last_retrieval_result: Optional[HybridRetrievalResult] = None

    @classmethod
    def from_corpus(
        cls,
        corpus: Literal["sample", "full"] = "full",
        *,
        chunks_path: Optional[Path | str] = None,
        storage_path: Optional[Path | str] = None,
        collection_name: Optional[str] = None,
        batch_size: int = DEFAULT_BATCH_SIZE,
        force_rebuild: bool = False,
        enable_semantic: bool = True,
        allow_bm25_fallback: bool = True,
        bm25_top_k: int = 10,
        semantic_top_k: int = 10,
        rrf_k: int = DEFAULT_RRF_K,
    ) -> tuple["HybridRetriever", Optional[IndexBuildReport]]:
        """Construct a ready-to-query HybridRetriever from a JSONL corpus."""
        chunks = load_chunks(path=chunks_path, corpus=corpus)
        bm25 = BM25Retriever(chunks)

        if not enable_semantic:
            retriever = cls(
                bm25_retriever=bm25,
                semantic_retriever=None,
                bm25_top_k=bm25_top_k,
                semantic_top_k=semantic_top_k,
                rrf_k=rrf_k,
                allow_bm25_fallback=allow_bm25_fallback,
                semantic_unavailable_reason="Semantic retrieval disabled by configuration.",
            )
            return retriever, None

        try:
            embedder = MiniLMEmbeddingProvider(batch_size=batch_size)
            target_collection = collection_name or collection_name_for_corpus(corpus)
            store = QdrantVectorStore(
                embedding_provider=embedder,
                collection_name=target_collection,
                storage_path=storage_path,
            )
            report = store.ensure_indexed(chunks, force_rebuild=force_rebuild)
            retriever = cls(
                bm25_retriever=bm25,
                semantic_retriever=store,
                bm25_top_k=bm25_top_k,
                semantic_top_k=semantic_top_k,
                rrf_k=rrf_k,
                allow_bm25_fallback=allow_bm25_fallback,
            )
            return retriever, report
        except Exception as exc:
            if not allow_bm25_fallback:
                raise
            reason = f"{type(exc).__name__}: {exc}"
            logger.warning(
                "Semantic retrieval initialization failed (%s); falling back to BM25-only.",
                reason,
            )
            retriever = cls(
                bm25_retriever=bm25,
                semantic_retriever=None,
                bm25_top_k=bm25_top_k,
                semantic_top_k=semantic_top_k,
                rrf_k=rrf_k,
                allow_bm25_fallback=True,
                semantic_unavailable_reason=reason,
            )
            return retriever, None

    def _retrieve_single_scope(
        self,
        query: str,
        *,
        scope_companies: Optional[Sequence[CompanyId]],
        final_k: int,
    ) -> tuple[list[FusedChunk], float, float, bool, Optional[str]]:
        bm25_k = max(self.bm25_top_k, final_k)
        semantic_k = max(self.semantic_top_k, final_k)
        effective_query = (
            strip_company_mentions(query) if scope_companies else query
        )

        bm25_start = time.perf_counter()
        bm25_results: list[ScoredChunk] = self.bm25_retriever.retrieve_with_scores(
            query=effective_query,
            top_k=bm25_k,
            company_ids=scope_companies,
        )
        bm25_ms = (time.perf_counter() - bm25_start) * 1000.0

        semantic_results: list[ScoredChunk] = []
        semantic_ms = 0.0
        used_fallback = False
        fallback_reason: Optional[str] = None

        if self.semantic_retriever is None:
            used_fallback = True
            fallback_reason = (
                self._semantic_unavailable_reason or "Semantic retriever is unavailable."
            )
            logger.warning("Using BM25-only fallback: %s", fallback_reason)
        else:
            sem_start = time.perf_counter()
            try:
                semantic_results = self.semantic_retriever.retrieve_with_scores(
                    query=effective_query,
                    top_k=semantic_k,
                    company_ids=scope_companies,
                )
            except Exception as exc:
                if not self.allow_bm25_fallback:
                    raise
                used_fallback = True
                fallback_reason = f"{type(exc).__name__}: {exc}"
                logger.warning(
                    "Semantic retrieval failed during query (%s); falling back to BM25-only.",
                    fallback_reason,
                )
            semantic_ms = (time.perf_counter() - sem_start) * 1000.0

        ranked_lists: dict[str, Sequence[ScoredChunk]] = {"bm25": bm25_results}
        if semantic_results:
            ranked_lists["semantic"] = semantic_results

        fused = reciprocal_rank_fusion(
            ranked_lists,
            k=self.rrf_k,
            top_k=final_k,
        )
        return fused, bm25_ms, semantic_ms, used_fallback, fallback_reason

    def retrieve_with_details(
        self,
        query: str,
        top_k: int = 8,
        company_ids: Optional[Sequence[CompanyId]] = None,
    ) -> HybridRetrievalResult:
        """Retrieve ranked evidence with RRF scores, company detection, and latency metrics."""
        total_start = time.perf_counter()

        if top_k <= 0 or not query or not query.strip():
            result = HybridRetrievalResult(
                query=query,
                chunks=[],
                scored_chunks=[],
                detected_companies=[],
                effective_companies=list(company_ids) if company_ids is not None else None,
                is_comparative=False,
                used_fallback=False,
                fallback_reason=None,
                bm25_latency_ms=0.0,
                semantic_latency_ms=0.0,
                total_latency_ms=(time.perf_counter() - total_start) * 1000.0,
            )
            self.last_retrieval_result = result
            return result

        if company_ids is not None:
            effective_companies: Optional[list[CompanyId]] = list(dict.fromkeys(company_ids))
            detected_companies = list(effective_companies)
            is_comparative = len(effective_companies) >= 2
            if not effective_companies:
                result = HybridRetrievalResult(
                    query=query,
                    chunks=[],
                    scored_chunks=[],
                    detected_companies=[],
                    effective_companies=[],
                    is_comparative=False,
                    used_fallback=False,
                    fallback_reason=None,
                    bm25_latency_ms=0.0,
                    semantic_latency_ms=0.0,
                    total_latency_ms=(time.perf_counter() - total_start) * 1000.0,
                )
                self.last_retrieval_result = result
                return result
        else:
            analysis = analyze_company_query(query)
            detected_companies = analysis.explicit_companies
            effective_companies = analysis.target_companies
            is_comparative = analysis.is_comparative

        if is_comparative and effective_companies and len(effective_companies) >= 2:
            per_company_results: dict[CompanyId, list[FusedChunk]] = {}
            total_bm25_ms = 0.0
            total_semantic_ms = 0.0
            used_fallback = False
            fallback_reason: Optional[str] = None

            for cid in effective_companies:
                fused_c, bm25_ms, sem_ms, fb, fb_reason = self._retrieve_single_scope(
                    query,
                    scope_companies=[cid],
                    final_k=top_k,
                )
                per_company_results[cid] = fused_c
                total_bm25_ms += bm25_ms
                total_semantic_ms += sem_ms
                if fb:
                    used_fallback = True
                    fallback_reason = fallback_reason or fb_reason

            # Interleave round-robin across companies so no single company dominates.
            merged: list[FusedChunk] = []
            seen_ids: set[str] = set()
            max_depth = max(
                (len(items) for items in per_company_results.values()),
                default=0,
            )
            for idx in range(max_depth):
                for cid in effective_companies:
                    items = per_company_results[cid]
                    if idx < len(items):
                        item = items[idx]
                        if item.chunk.chunk_id not in seen_ids:
                            seen_ids.add(item.chunk.chunk_id)
                            merged.append(item)
                            if len(merged) >= top_k:
                                break
                if len(merged) >= top_k:
                    break

            result = HybridRetrievalResult(
                query=query,
                chunks=[item.chunk for item in merged],
                scored_chunks=merged,
                detected_companies=detected_companies,
                effective_companies=effective_companies,
                is_comparative=True,
                used_fallback=used_fallback,
                fallback_reason=fallback_reason,
                bm25_latency_ms=total_bm25_ms,
                semantic_latency_ms=total_semantic_ms,
                total_latency_ms=(time.perf_counter() - total_start) * 1000.0,
            )
            self.last_retrieval_result = result
            return result

        fused, bm25_ms, sem_ms, used_fallback, fallback_reason = (
            self._retrieve_single_scope(
                query,
                scope_companies=effective_companies,
                final_k=top_k,
            )
        )
        result = HybridRetrievalResult(
            query=query,
            chunks=[item.chunk for item in fused],
            scored_chunks=fused,
            detected_companies=detected_companies,
            effective_companies=effective_companies,
            is_comparative=False,
            used_fallback=used_fallback,
            fallback_reason=fallback_reason,
            bm25_latency_ms=bm25_ms,
            semantic_latency_ms=sem_ms,
            total_latency_ms=(time.perf_counter() - total_start) * 1000.0,
        )
        self.last_retrieval_result = result
        return result

    def retrieve(
        self,
        query: str,
        top_k: int = 8,
        company_ids: Optional[Sequence[CompanyId]] = None,
    ) -> list[DocumentChunk]:
        """Retrieve top-k relevant DocumentChunk records matching ``Retriever`` protocol."""
        return self.retrieve_with_details(
            query=query,
            top_k=top_k,
            company_ids=company_ids,
        ).chunks
