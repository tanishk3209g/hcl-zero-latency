"""Shared Pydantic schemas and module interfaces for FinLens AI."""

from .common import (
    COMPANY_NAMES,
    NOT_FOUND_ANSWER,
    PROVISIONAL_FISCAL_YEAR,
    CompanyId,
    ErrorResponse,
    HealthResponse,
)
from .document import (
    CompaniesResponse,
    CompanySummary,
    DocumentChunk,
    SourceRecord,
    SourcesResponse,
)
from .interfaces import (
    DocumentIngestor,
    EmbeddingProvider,
    FinancialAnalytics,
    LLMProvider,
    PDFExtractor,
    RAGEngine,
    Retriever,
)
from .metrics import (
    ComparisonDataPoint,
    ComparisonResponse,
    FinancialMetric,
    MetricsResponse,
)
from .qa import AnswerStatus, AskRequest, AskResponse, Citation

__all__ = [
    "COMPANY_NAMES",
    "NOT_FOUND_ANSWER",
    "PROVISIONAL_FISCAL_YEAR",
    "AnswerStatus",
    "AskRequest",
    "AskResponse",
    "Citation",
    "CompaniesResponse",
    "CompanyId",
    "CompanySummary",
    "ComparisonDataPoint",
    "ComparisonResponse",
    "DocumentChunk",
    "DocumentIngestor",
    "EmbeddingProvider",
    "ErrorResponse",
    "FinancialAnalytics",
    "FinancialMetric",
    "HealthResponse",
    "LLMProvider",
    "MetricsResponse",
    "PDFExtractor",
    "RAGEngine",
    "Retriever",
    "SourceRecord",
    "SourcesResponse",
]
