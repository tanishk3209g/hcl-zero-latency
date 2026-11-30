"""Grounded answer generation and citation validation package for FinLens AI."""

import os

from .citation_validator import CitationValidationReport, CitationValidator
from .evidence_checker import (
    EvidenceAssessment,
    EvidenceChecker,
    build_expansion_query,
    detect_out_of_scope,
    is_numerical_metric_query,
)
from .exceptions import (
    InvalidQuestionError,
    LLMConfigurationError,
    LLMProviderError,
    RAGNotReadyError,
)
from .fallback import ExtractiveFallback
from .gemini_provider import (
    DEFAULT_LLM_PROVIDER,
    DEFAULT_MAX_RETRIES,
    DEFAULT_TEMPERATURE,
    DEFAULT_TIMEOUT_SECONDS,
    GeminiProvider,
    build_gemini_response_schema,
    load_repo_dotenv,
)
from .prompt_builder import (
    ClaimEvidence,
    EvidenceItem,
    StructuredLLMResponse,
    build_evidence_map,
    build_system_prompt,
    build_user_prompt,
)
from .rag_engine import FinLensRAGEngine, RAGRunMetrics


def get_rag_engine() -> FinLensRAGEngine:
    """Factory wired by backend/app/api/services.py."""
    load_repo_dotenv()
    enable_semantic = os.getenv("ENABLE_SEMANTIC", "1").strip().lower() not in {"0", "false", "no", "off"}
    return FinLensRAGEngine.from_defaults(
        require_llm=False,
        verify_model=False,
        allow_extractive_fallback=True,
        enable_semantic=enable_semantic,
    )


__all__ = [
    "CitationValidationReport",
    "CitationValidator",
    "ClaimEvidence",
    "DEFAULT_LLM_PROVIDER",
    "DEFAULT_MAX_RETRIES",
    "DEFAULT_TEMPERATURE",
    "DEFAULT_TIMEOUT_SECONDS",
    "EvidenceAssessment",
    "EvidenceChecker",
    "EvidenceItem",
    "ExtractiveFallback",
    "FinLensRAGEngine",
    "GeminiProvider",
    "InvalidQuestionError",
    "LLMConfigurationError",
    "LLMProviderError",
    "RAGNotReadyError",
    "RAGRunMetrics",
    "StructuredLLMResponse",
    "build_evidence_map",
    "build_expansion_query",
    "build_gemini_response_schema",
    "build_system_prompt",
    "build_user_prompt",
    "detect_out_of_scope",
    "get_rag_engine",
    "is_numerical_metric_query",
    "load_repo_dotenv",
]
