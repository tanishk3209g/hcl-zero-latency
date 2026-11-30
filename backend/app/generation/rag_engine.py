"""End-to-end FinLens AI RAG Engine implementing the RAGEngine protocol."""

from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Optional, Sequence

from pydantic import ValidationError

from app.retrieval import HybridRetriever, analyze_company_query
from app.schemas import AskResponse, CompanyId, DocumentChunk, LLMProvider, NOT_FOUND_ANSWER, Retriever

from .citation_validator import CitationValidationReport, CitationValidator
from .evidence_checker import EvidenceAssessment, EvidenceChecker, detect_out_of_scope
from .exceptions import (
    InvalidQuestionError,
    LLMConfigurationError,
    LLMProviderError,
    RAGNotReadyError,
)
from .fallback import ExtractiveFallback
from .gemini_provider import GeminiProvider
from .prompt_builder import (
    StructuredLLMResponse,
    build_evidence_map,
    build_system_prompt,
    build_user_prompt,
)

logger = logging.getLogger(__name__)

_JSON_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


@dataclass(frozen=True)
class RAGRunMetrics:
    """Telemetry recorded per ``answer_question`` call for debugging and benchmarking."""

    question: str
    retrieval_latency_ms: float
    expansion_latency_ms: float
    generation_latency_ms: float
    validation_latency_ms: float
    total_latency_ms: float
    expansion_triggered: bool
    used_extractive_fallback: bool
    retrieved_chunk_count: int
    usable_chunk_count: int
    citation_count: int
    status: str


def _parse_structured_response(raw_output: str) -> StructuredLLMResponse:
    if not isinstance(raw_output, str) or not raw_output.strip():
        raise LLMProviderError(
            "LLM returned an empty response.",
            category="malformed_response",
        )

    cleaned = _JSON_FENCE_RE.sub("", raw_output.strip()).strip()
    try:
        payload = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise LLMProviderError(
            f"Malformed JSON from LLM: {exc.msg}",
            category="malformed_response",
        ) from exc

    try:
        return StructuredLLMResponse.model_validate(payload)
    except ValidationError as exc:
        raise LLMProviderError(
            f"LLM JSON did not match StructuredLLMResponse schema: {exc}",
            category="malformed_response",
        ) from exc


def _merge_chunks_preserving_order(
    primary: Sequence[DocumentChunk],
    secondary: Sequence[DocumentChunk],
) -> list[DocumentChunk]:
    merged: list[DocumentChunk] = []
    seen: set[str] = set()
    for chunk in (*primary, *secondary):
        if chunk.chunk_id not in seen:
            seen.add(chunk.chunk_id)
            merged.append(chunk)
    return merged


class FinLensRAGEngine:
    """Grounded RAG engine coordinating retrieval, sufficiency, Gemini generation, and citation validation."""

    def __init__(
        self,
        retriever: Retriever,
        llm_provider: Optional[LLMProvider] = None,
        *,
        top_k: int = 6,
        expanded_top_k: int = 12,
        allow_extractive_fallback: bool = True,
        evidence_checker: Optional[EvidenceChecker] = None,
        citation_validator: Optional[CitationValidator] = None,
        extractive_fallback: Optional[ExtractiveFallback] = None,
        llm_init_error: Optional[Exception] = None,
    ) -> None:
        if top_k <= 0 or expanded_top_k < top_k:
            raise ValueError("Require 0 < top_k <= expanded_top_k.")

        self.retriever = retriever
        self.llm_provider = llm_provider
        self.top_k = top_k
        self.expanded_top_k = expanded_top_k
        self.allow_extractive_fallback = allow_extractive_fallback
        self.evidence_checker = evidence_checker or EvidenceChecker()
        self.citation_validator = citation_validator or CitationValidator()
        self.extractive_fallback = extractive_fallback or ExtractiveFallback()
        self._llm_init_error = llm_init_error

        self.last_run_metrics: Optional[RAGRunMetrics] = None
        self.last_assessment: Optional[EvidenceAssessment] = None
        self.last_validation_report: Optional[CitationValidationReport] = None

    @classmethod
    def from_defaults(
        cls,
        *,
        corpus: Literal["sample", "full"] = "full",
        chunks_path: Optional[Path | str] = None,
        storage_path: Optional[Path | str] = None,
        collection_name: Optional[str] = None,
        top_k: int = 6,
        expanded_top_k: int = 12,
        allow_extractive_fallback: bool = True,
        enable_semantic: bool = True,
        require_llm: bool = True,
        verify_model: bool = True,
        timeout_seconds: float = 30.0,
        max_retries: int = 2,
    ) -> "FinLensRAGEngine":
        """Initialize the singleton-ready RAGEngine once (corpus, Qdrant, MiniLM, Gemini)."""
        try:
            retriever, _ = HybridRetriever.from_corpus(
                corpus=corpus,
                chunks_path=chunks_path,
                storage_path=storage_path,
                collection_name=collection_name,
                enable_semantic=enable_semantic,
            )
        except FileNotFoundError as exc:
            raise RAGNotReadyError(f"Required corpus file missing: {exc}") from exc
        except Exception as exc:
            raise RAGNotReadyError(
                f"Failed to initialize retrieval engine: {type(exc).__name__}: {exc}"
            ) from exc

        llm_provider: Optional[GeminiProvider] = None
        llm_init_error: Optional[Exception] = None
        try:
            llm_provider = GeminiProvider(
                timeout_seconds=timeout_seconds,
                max_retries=max_retries,
                verify_model=verify_model,
            )
        except (LLMConfigurationError, LLMProviderError) as exc:
            if require_llm:
                raise
            llm_init_error = exc
            logger.warning("GeminiProvider unavailable during startup: %s", exc)

        return cls(
            retriever=retriever,
            llm_provider=llm_provider,
            top_k=top_k,
            expanded_top_k=expanded_top_k,
            allow_extractive_fallback=allow_extractive_fallback,
            llm_init_error=llm_init_error,
        )

    def answer_question(self, question: str) -> AskResponse:
        """Answer a natural-language question with verified citations or strict refusal."""
        total_start = time.perf_counter()

        if not isinstance(question, str) or not question.strip():
            raise InvalidQuestionError("Question must be a non-empty string.")

        clean_question = question.strip()
        company_analysis = analyze_company_query(clean_question)
        requested_companies: list[CompanyId] = list(
            company_analysis.target_companies or []
        )

        # 1. Early out-of-scope refusal (future forecasts, live stock prices, weather)
        if detect_out_of_scope(clean_question) is not None:
            assessment = self.evidence_checker.assess(
                clean_question,
                [],
                requested_companies=requested_companies or None,
                allow_expansion=False,
            )
            self.last_assessment = assessment
            self.last_validation_report = None
            resp = AskResponse(
                answer=NOT_FOUND_ANSWER,
                status="not_found",
                citations=[],
                missing_companies=requested_companies,
            )
            self.last_run_metrics = RAGRunMetrics(
                question=clean_question,
                retrieval_latency_ms=0.0,
                expansion_latency_ms=0.0,
                generation_latency_ms=0.0,
                validation_latency_ms=0.0,
                total_latency_ms=(time.perf_counter() - total_start) * 1000.0,
                expansion_triggered=False,
                used_extractive_fallback=False,
                retrieved_chunk_count=0,
                usable_chunk_count=0,
                citation_count=0,
                status=resp.status,
            )
            return resp

        # 2. Primary hybrid retrieval
        ret_start = time.perf_counter()
        chunks = self.retriever.retrieve(
            clean_question,
            top_k=self.top_k,
            company_ids=requested_companies or None,
        )
        retrieval_ms = (time.perf_counter() - ret_start) * 1000.0

        # 3. Evidence sufficiency assessment + at most one bounded expansion
        assessment = self.evidence_checker.assess(
            clean_question,
            chunks,
            requested_companies=requested_companies or None,
            allow_expansion=True,
        )

        expansion_ms = 0.0
        expansion_triggered = False
        if assessment.needs_expansion and assessment.expansion_query:
            expansion_triggered = True
            exp_start = time.perf_counter()
            target_scope = (
                assessment.missing_companies
                if assessment.missing_companies and assessment.covered_companies
                else (requested_companies or None)
            )
            expanded_chunks = self.retriever.retrieve(
                assessment.expansion_query,
                top_k=self.expanded_top_k,
                company_ids=target_scope,
            )
            expansion_ms = (time.perf_counter() - exp_start) * 1000.0
            chunks = _merge_chunks_preserving_order(chunks, expanded_chunks)
            assessment = self.evidence_checker.assess(
                clean_question,
                chunks,
                requested_companies=requested_companies or None,
                allow_expansion=False,
            )

        self.last_assessment = assessment

        # 4. Strict refusal when evidence is insufficient after bounded retrieval
        if not assessment.sufficient or not assessment.usable_chunks:
            self.last_validation_report = None
            resp = AskResponse(
                answer=NOT_FOUND_ANSWER,
                status="not_found",
                citations=[],
                missing_companies=assessment.missing_companies or requested_companies,
            )
            self.last_run_metrics = RAGRunMetrics(
                question=clean_question,
                retrieval_latency_ms=retrieval_ms,
                expansion_latency_ms=expansion_ms,
                generation_latency_ms=0.0,
                validation_latency_ms=0.0,
                total_latency_ms=(time.perf_counter() - total_start) * 1000.0,
                expansion_triggered=expansion_triggered,
                used_extractive_fallback=False,
                retrieved_chunk_count=len(chunks),
                usable_chunk_count=0,
                citation_count=0,
                status=resp.status,
            )
            return resp

        # 5. Grounded prompt preparation
        evidence_items = build_evidence_map(assessment.usable_chunks)
        system_prompt = build_system_prompt()
        user_prompt = build_user_prompt(
            clean_question,
            evidence_items,
            requested_companies=requested_companies or None,
            comparability_notes=assessment.comparability_notes,
        )

        # 6. LLM generation with conservative extractive fallback on provider failures
        gen_start = time.perf_counter()
        used_fallback = False
        try:
            if self.llm_provider is None:
                raise (
                    self._llm_init_error
                    if self._llm_init_error is not None
                    else LLMConfigurationError("No LLM provider configured.")
                )
            raw_output = self.llm_provider.generate(system_prompt, user_prompt)
            structured = _parse_structured_response(raw_output)
        except (LLMConfigurationError, LLMProviderError) as exc:
            generation_ms = (time.perf_counter() - gen_start) * 1000.0
            if self.allow_extractive_fallback:
                fallback_resp = self.extractive_fallback.build_response(
                    clean_question,
                    assessment,
                    requested_companies=requested_companies or None,
                )
                if fallback_resp is not None:
                    used_fallback = True
                    logger.warning(
                        "LLM generation failed (%s); returning conservative extractive fallback.",
                        exc,
                    )
                    self.last_validation_report = None
                    self.last_run_metrics = RAGRunMetrics(
                        question=clean_question,
                        retrieval_latency_ms=retrieval_ms,
                        expansion_latency_ms=expansion_ms,
                        generation_latency_ms=generation_ms,
                        validation_latency_ms=0.0,
                        total_latency_ms=(time.perf_counter() - total_start) * 1000.0,
                        expansion_triggered=expansion_triggered,
                        used_extractive_fallback=True,
                        retrieved_chunk_count=len(chunks),
                        usable_chunk_count=len(assessment.usable_chunks),
                        citation_count=len(fallback_resp.citations),
                        status=fallback_resp.status,
                    )
                    return fallback_resp
            raise

        generation_ms = (time.perf_counter() - gen_start) * 1000.0

        # 7. Programmatic claim & citation validation
        val_start = time.perf_counter()
        validation_report = self.citation_validator.validate(
            structured,
            evidence_items,
            requested_companies=requested_companies or None,
        )
        validation_ms = (time.perf_counter() - val_start) * 1000.0

        self.last_validation_report = validation_report
        final_resp = validation_report.response

        self.last_run_metrics = RAGRunMetrics(
            question=clean_question,
            retrieval_latency_ms=retrieval_ms,
            expansion_latency_ms=expansion_ms,
            generation_latency_ms=generation_ms,
            validation_latency_ms=validation_ms,
            total_latency_ms=(time.perf_counter() - total_start) * 1000.0,
            expansion_triggered=expansion_triggered,
            used_extractive_fallback=used_fallback,
            retrieved_chunk_count=len(chunks),
            usable_chunk_count=len(assessment.usable_chunks),
            citation_count=len(final_resp.citations),
            status=final_resp.status,
        )
        return final_resp
