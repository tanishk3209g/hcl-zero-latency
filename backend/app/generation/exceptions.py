"""Domain exceptions for the FinLens AI RAG generation pipeline."""

from __future__ import annotations

from typing import Optional


class InvalidQuestionError(ValueError):
    """Raised when the user question is empty or invalid (maps to HTTP 422)."""

    error_code = "INVALID_QUESTION"
    http_status = 422


class RAGNotReadyError(RuntimeError):
    """Raised when required corpus chunks or indexes are missing (maps to HTTP 503)."""

    error_code = "RAG_NOT_READY"
    http_status = 503


class LLMConfigurationError(RuntimeError):
    """Raised when LLM provider configuration or credentials are missing/invalid (HTTP 503)."""

    error_code = "LLM_UNCONFIGURED"
    http_status = 503


class LLMProviderError(RuntimeError):
    """Raised when upstream LLM generation fails, times out, or returns malformed output (HTTP 502)."""

    error_code = "LLM_PROVIDER_ERROR"
    http_status = 502

    def __init__(
        self,
        message: str,
        *,
        category: str = "provider_error",
        status_code: Optional[int] = None,
    ) -> None:
        super().__init__(message)
        self.category = category
        self.status_code = status_code
