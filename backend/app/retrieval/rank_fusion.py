"""Reciprocal Rank Fusion (RRF) for combining sparse and dense rankings."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping, Optional, Sequence

from app.schemas import DocumentChunk

from .bm25_retriever import ScoredChunk

DEFAULT_RRF_K = 60


@dataclass(frozen=True)
class FusedChunk:
    """Deduplicated hybrid retrieval result with internal RRF and rank metadata."""

    chunk: DocumentChunk
    rrf_score: float
    bm25_rank: Optional[int] = None
    bm25_score: Optional[float] = None
    semantic_rank: Optional[int] = None
    semantic_score: Optional[float] = None


def reciprocal_rank_fusion(
    ranked_lists: Mapping[str, Sequence[ScoredChunk]],
    *,
    k: int = DEFAULT_RRF_K,
    top_k: Optional[int] = None,
) -> list[FusedChunk]:
    """Fuse multiple ranked candidate lists using Reciprocal Rank Fusion.

    Computes ``RRF(d) = sum(1 / (k + rank(d)))`` over all lists containing ``d``,
    deduplicating by ``chunk.chunk_id`` and preserving original ``DocumentChunk``
    records.
    """
    if k <= 0:
        raise ValueError(f"RRF constant k must be positive, got {k}")
    if top_k is not None and top_k <= 0:
        return []

    scores: dict[str, float] = {}
    chunks: dict[str, DocumentChunk] = {}
    bm25_meta: dict[str, tuple[int, float]] = {}
    semantic_meta: dict[str, tuple[int, float]] = {}
    best_rank: dict[str, int] = {}

    for list_name, items in ranked_lists.items():
        seen_in_list: set[str] = set()
        for idx, item in enumerate(items, start=1):
            cid = item.chunk.chunk_id
            if cid in seen_in_list:
                continue
            seen_in_list.add(cid)

            rank = item.rank if item.rank >= 1 else idx
            chunks[cid] = item.chunk
            scores[cid] = scores.get(cid, 0.0) + (1.0 / (k + rank))

            if cid not in best_rank or rank < best_rank[cid]:
                best_rank[cid] = rank

            source = item.source or list_name
            if source == "bm25":
                bm25_meta[cid] = (rank, item.score)
            elif source == "semantic":
                semantic_meta[cid] = (rank, item.score)

    fused = [
        FusedChunk(
            chunk=chunks[cid],
            rrf_score=score,
            bm25_rank=bm25_meta[cid][0] if cid in bm25_meta else None,
            bm25_score=bm25_meta[cid][1] if cid in bm25_meta else None,
            semantic_rank=semantic_meta[cid][0] if cid in semantic_meta else None,
            semantic_score=semantic_meta[cid][1] if cid in semantic_meta else None,
        )
        for cid, score in scores.items()
    ]

    fused.sort(
        key=lambda item: (
            -item.rrf_score,
            best_rank[item.chunk.chunk_id],
            item.chunk.chunk_id,
        )
    )

    if top_k is not None:
        return fused[:top_k]
    return fused
