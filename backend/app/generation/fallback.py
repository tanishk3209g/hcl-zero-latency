"""Conservative extractive fallback when Gemini is unavailable."""

from __future__ import annotations

import re
from typing import Optional, Sequence

from app.retrieval.bm25_retriever import tokenize_financial_text
from app.retrieval.company_filter import strip_company_mentions
from app.schemas import AnswerStatus, AskResponse, Citation, CompanyId, DocumentChunk

from .evidence_checker import (
    _TOPIC_SYNONYMS,
    EvidenceAssessment,
    _extract_topic_tokens,
    _has_quantitative_figures,
)

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|\n{2,}")


def _score_sentence(
    sentence: str,
    topic_tokens: Sequence[str],
    *,
    is_numerical: bool,
) -> int:
    tokens = set(tokenize_financial_text(sentence))
    if not tokens:
        return 0
    hits = 0
    for tok in topic_tokens:
        if tok in tokens or any(syn in tokens for syn in _TOPIC_SYNONYMS.get(tok, ())):
            hits += 1
        elif len(tok) >= 4 and any(t.startswith(tok[:4]) for t in tokens):
            hits += 1
    if is_numerical and _has_quantitative_figures(sentence):
        hits += 1
    return hits


def _best_verbatim_excerpt(
    chunk: DocumentChunk,
    topic_tokens: Sequence[str],
    *,
    is_numerical: bool,
    max_chars: int = 550,
) -> tuple[str, int]:
    # Collapse single PDF line-wrap newlines into spaces while keeping paragraph breaks.
    unwrapped = re.sub(r"(?<!\n)\n(?!\n)", " ", chunk.text)
    candidates = [
        " ".join(s.split())
        for s in _SENTENCE_SPLIT_RE.split(unwrapped)
        if len(s.strip()) >= 20
    ]
    if not candidates:
        cleaned = " ".join(chunk.text.split())
        return (
            cleaned[: max_chars - 3] + "..." if len(cleaned) > max_chars else cleaned,
            _score_sentence(cleaned, topic_tokens, is_numerical=is_numerical),
        )

    scored = [
        (
            _score_sentence(sent, topic_tokens, is_numerical=is_numerical),
            -idx,
            sent,
        )
        for idx, sent in enumerate(candidates)
    ]
    scored.sort(reverse=True)

    best_score = scored[0][0]
    first_idx = -scored[0][1]
    picked_pairs = [(first_idx, scored[0][2])]
    if len(scored) > 1 and scored[1][0] > 0:
        second_idx = -scored[1][1]
        ordered = sorted([(first_idx, scored[0][2]), (second_idx, scored[1][2])])
        separator = " ... " if (ordered[1][0] - ordered[0][0]) > 1 else " "
        candidate_excerpt = f"{ordered[0][1]}{separator}{ordered[1][1]}"
        if len(candidate_excerpt) <= max_chars:
            excerpt = candidate_excerpt
        else:
            excerpt = picked_pairs[0][1]
    else:
        excerpt = picked_pairs[0][1]

    excerpt = " ".join(excerpt.split())
    if len(excerpt) > max_chars:
        excerpt = excerpt[: max_chars - 3].rsplit(" ", 1)[0] + "..."
    return excerpt, best_score


class ExtractiveFallback:
    """Build a conservative extractive AskResponse when Gemini fails on strong evidence."""

    def build_response(
        self,
        question: str,
        assessment: EvidenceAssessment,
        *,
        requested_companies: Optional[Sequence[CompanyId]] = None,
        max_citations: int = 4,
    ) -> Optional[AskResponse]:
        """Return an extractive AskResponse only if evidence directly answers the question.

        Returns ``None`` if retrieved chunks are not strong enough for a reliable
        extractive response, allowing the caller to raise the upstream technical error.
        """
        if assessment.is_out_of_scope or not assessment.sufficient or not assessment.usable_chunks:
            return None

        topic_tokens = _extract_topic_tokens(strip_company_mentions(question))
        min_sentence_score = 2 if (len(topic_tokens) >= 2 or assessment.is_numerical_query) else 1

        selected: list[tuple[DocumentChunk, str]] = []
        seen_chunk_ids: set[str] = set()

        if requested_companies:
            requested = list(dict.fromkeys(requested_companies))
            for cid in requested:
                for chunk in assessment.usable_chunks:
                    if chunk.company_id != cid or chunk.chunk_id in seen_chunk_ids:
                        continue
                    excerpt, score = _best_verbatim_excerpt(
                        chunk,
                        topic_tokens,
                        is_numerical=assessment.is_numerical_query,
                    )
                    if score >= min_sentence_score and (
                        not assessment.is_numerical_query or _has_quantitative_figures(chunk.text)
                    ):
                        selected.append((chunk, excerpt))
                        seen_chunk_ids.add(chunk.chunk_id)
                        break
        else:
            for chunk in assessment.usable_chunks:
                if chunk.chunk_id in seen_chunk_ids:
                    continue
                excerpt, score = _best_verbatim_excerpt(
                    chunk,
                    topic_tokens,
                    is_numerical=assessment.is_numerical_query,
                )
                if score >= min_sentence_score and (
                    not assessment.is_numerical_query or _has_quantitative_figures(chunk.text)
                ):
                    selected.append((chunk, excerpt))
                    seen_chunk_ids.add(chunk.chunk_id)
                if len(selected) >= max_citations:
                    break

        if not selected:
            return None

        selected = selected[:max_citations]
        citations: list[Citation] = []
        answer_parts: list[str] = []

        for idx, (chunk, excerpt) in enumerate(selected, start=1):
            cid_label = f"S{idx}"
            citations.append(
                Citation(
                    citation_id=cid_label,
                    company_id=chunk.company_id,
                    company=chunk.company,
                    report_title=chunk.report_title,
                    fiscal_year=chunk.fiscal_year,
                    pdf_page=chunk.pdf_page,
                    section=chunk.section,
                    excerpt=excerpt,
                    pdf_url=f"/api/reports/{chunk.company_id}#page={chunk.pdf_page}",
                )
            )
            answer_parts.append(
                f"{chunk.company} (FY {chunk.fiscal_year}, PDF p.{chunk.pdf_page}): "
                f'"{excerpt}" [{cid_label}]'
            )

        covered = {chunk.company_id for chunk, _ in selected}
        missing: list[CompanyId] = []
        if requested_companies:
            missing = [
                cid for cid in dict.fromkeys(requested_companies) if cid not in covered
            ]

        status: AnswerStatus = "partially_answered" if missing else "answered"
        answer = "Extractive fallback (LLM unavailable): " + " ".join(answer_parts)
        if missing:
            answer += (
                " Evidence was not found in the retrieved excerpts for: "
                + ", ".join(missing)
                + "."
            )

        return AskResponse(
            answer=answer,
            status=status,
            citations=citations,
            missing_companies=missing,
        )
