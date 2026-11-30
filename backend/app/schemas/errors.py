"""Exceptions that map 1:1 to the ErrorResponse codes in docs/api_contracts.md.

Other modules should raise these (e.g. Member 1: LLMProviderError when Gemini fails)
instead of returning a fake 'not_found' answer for a technical failure.
"""
from typing import Optional


class ApiError(Exception):
    status_code = 500
    error_code = "INTERNAL_ERROR"
    default_detail = "Unexpected backend error."

    def __init__(self, detail: Optional[str] = None, *, status_code: Optional[int] = None,
                 error_code: Optional[str] = None):
        self.detail = detail or self.default_detail
        if status_code is not None:
            self.status_code = status_code
        if error_code is not None:
            self.error_code = error_code
        super().__init__(self.detail)


class InvalidQuestionError(ApiError):
    status_code, error_code, default_detail = 422, "INVALID_QUESTION", "Question must not be blank."


class RAGNotReadyError(ApiError):
    status_code, error_code, default_detail = 503, "RAG_NOT_READY", "Chunks or indexes are not available yet."


class LLMUnconfiguredError(ApiError):
    status_code, error_code, default_detail = 503, "LLM_UNCONFIGURED", "LLM provider credentials are not set."


class LLMProviderError(ApiError):
    status_code, error_code, default_detail = 502, "LLM_PROVIDER_ERROR", "Upstream LLM provider failed or timed out."


class MetricsNotReadyError(ApiError):
    status_code, error_code, default_detail = 503, "METRICS_NOT_READY", "Verified metrics have not been generated yet."


class MetricNotFoundError(ApiError):
    status_code, error_code, default_detail = 404, "METRIC_NOT_FOUND", "Unknown metric."


class ReportNotFoundError(ApiError):
    status_code, error_code, default_detail = 404, "REPORT_NOT_FOUND", "Report PDF not found under data/reports/."
