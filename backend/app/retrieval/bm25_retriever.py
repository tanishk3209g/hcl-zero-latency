"""BM25 keyword retrieval tailored for financial annual reports."""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from typing import Optional, Sequence

from rank_bm25 import BM25Okapi

from app.schemas import CompanyId, DocumentChunk

_POSSESSIVE_RE = re.compile(r"['’]s\b")
_TOKEN_RE = re.compile(r"[a-z0-9]+(?:[-./][a-z0-9]+)*")
_SPLIT_COMPOUND_RE = re.compile(r"[-/]")

# Minimal grammatical glue words; preserves financial abbreviations (AI, IT, PAT, EBIT, FY26, etc.).
_MINIMAL_STOPWORDS: frozenset[str] = frozenset(
    {
        "a",
        "am",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "been",
        "being",
        "by",
        "did",
        "do",
        "does",
        "for",
        "from",
        "how",
        "in",
        "is",
        "its",
        "of",
        "on",
        "or",
        "that",
        "the",
        "their",
        "these",
        "this",
        "those",
        "to",
        "was",
        "were",
        "what",
        "when",
        "where",
        "which",
        "who",
        "whom",
        "whose",
        "why",
        "with",
    }
)


@dataclass(frozen=True)
class ScoredChunk:
    """Internal retrieval candidate with its retriever-specific score and 1-based rank."""

    chunk: DocumentChunk
    score: float
    rank: int
    source: str


def tokenize_financial_text(text: str) -> list[str]:
    """Tokenize financial report text while preserving domain terminology and codes.

    Preserves case-insensitive tokens such as ``ebitda``, ``ebit``, ``pat``,
    ``eps``, ``ai``, ``genai``, ``fy26``, ``2025-26``, and decimal numbers.
    """
    if not text:
        return []

    normalized = _POSSESSIVE_RE.sub("", text.lower())
    raw_tokens = _TOKEN_RE.findall(normalized)
    if not raw_tokens:
        return []

    expanded: list[str] = []
    for token in raw_tokens:
        expanded.append(token)
        # Split alphabetic hyphen/slash compounds (e.g. "ai-first" -> also emit "ai", "first")
        # while keeping pure numeric ranges/dates like "2025-26" intact.
        if ("-" in token or "/" in token) and any(ch.isalpha() for ch in token):
            for part in _SPLIT_COMPOUND_RE.split(token):
                if part and part != token:
                    expanded.append(part)

    filtered = [tok for tok in expanded if tok not in _MINIMAL_STOPWORDS]
    return filtered if filtered else expanded


def _chunk_bm25_text(chunk: DocumentChunk) -> str:
    if chunk.section and chunk.section.lower() not in chunk.text.lower():
        return f"{chunk.section}\n{chunk.text}"
    return chunk.text


class BM25Retriever:
    """In-memory BM25Okapi keyword retriever with prebuilt per-company indexes."""

    def __init__(self, chunks: Sequence[DocumentChunk]) -> None:
        if not chunks:
            raise ValueError("Cannot build BM25Retriever from an empty chunk sequence.")

        start = time.perf_counter()
        self._chunks: list[DocumentChunk] = list(chunks)
        self._chunk_by_id: dict[str, DocumentChunk] = {
            chunk.chunk_id: chunk for chunk in self._chunks
        }

        tokenized_corpus = [
            tokenize_financial_text(_chunk_bm25_text(chunk)) for chunk in self._chunks
        ]
        self._full_index = BM25Okapi(tokenized_corpus)

        # Precompute company index positions once so company-filtered queries reuse the
        # global IDF statistics without rebuilding BM25 or collapsing on small slices.
        self._company_positions: dict[CompanyId, list[int]] = {}
        for idx, chunk in enumerate(self._chunks):
            self._company_positions.setdefault(chunk.company_id, []).append(idx)

        self.build_time_seconds: float = time.perf_counter() - start

    @property
    def chunk_count(self) -> int:
        """Return the number of indexed DocumentChunk records."""
        return len(self._chunks)

    @property
    def indexed_companies(self) -> tuple[CompanyId, ...]:
        """Return the company IDs present in the BM25 index."""
        return tuple(self._company_positions.keys())

    def retrieve_with_scores(
        self,
        query: str,
        top_k: int = 10,
        company_ids: Optional[Sequence[CompanyId]] = None,
    ) -> list[ScoredChunk]:
        """Retrieve ranked BM25 candidates with positive relevance scores."""
        if top_k <= 0:
            return []

        query_tokens = tokenize_financial_text(query)
        if not query_tokens:
            return []

        raw_scores = self._full_index.get_scores(query_tokens)

        if company_ids is not None:
            requested = list(dict.fromkeys(company_ids))
            if not requested:
                return []
            target_positions: list[int] = []
            for cid in requested:
                target_positions.extend(self._company_positions.get(cid, ()))
            if not target_positions:
                return []
            candidates = [
                (float(raw_scores[pos]), self._chunks[pos])
                for pos in target_positions
                if raw_scores[pos] > 0.0
            ]
        else:
            candidates = [
                (float(score), chunk)
                for chunk, score in zip(self._chunks, raw_scores)
                if score > 0.0
            ]

        if not candidates:
            return []

        candidates.sort(key=lambda item: (-item[0], item[1].chunk_id))
        top_candidates = candidates[:top_k]
        return [
            ScoredChunk(chunk=chunk, score=score, rank=idx, source="bm25")
            for idx, (score, chunk) in enumerate(top_candidates, start=1)
        ]

    def retrieve(
        self,
        query: str,
        top_k: int = 8,
        company_ids: Optional[Sequence[CompanyId]] = None,
    ) -> list[DocumentChunk]:
        """Retrieve top-k relevant DocumentChunk records matching ``Retriever`` protocol."""
        return [
            item.chunk
            for item in self.retrieve_with_scores(
                query=query,
                top_k=top_k,
                company_ids=company_ids,
            )
        ]
