"""Abstract module interfaces (typing.Protocol) for swappable implementations.

These interfaces decouple PDF extraction, embeddings, retrieval, LLM generation,
and financial analytics from FastAPI routing and from each other.
"""

from pathlib import Path
from typing import Optional, Protocol, Sequence

from .common import CompanyId
from .document import DocumentChunk, SourceRecord
from .metrics import ComparisonResponse, FinancialMetric
from .qa import AskResponse


class PDFExtractor(Protocol):
    """Pluggable PDF page text/table extractor (e.g., PyMuPDF, pdfplumber)."""

    def extract_pages(self, pdf_path: Path) -> list[dict[str, object]]:
        """Extract ordered page records with 1-based `pdf_page` numbers."""
        ...


class DocumentIngestor(Protocol):
    """Document processing boundary: PDF files -> page-aware JSONL chunks."""

    def ingest_report(
        self,
        pdf_path: Path,
        source: SourceRecord,
    ) -> list[DocumentChunk]:
        """Process one PDF into validated page-aware DocumentChunk records."""
        ...

    def write_chunks_jsonl(
        self,
        chunks: Sequence[DocumentChunk],
        output_path: Path,
    ) -> Path:
        """Persist DocumentChunk records as UTF-8 JSONL."""
        ...


class EmbeddingProvider(Protocol):
    """Pluggable text embedding provider (e.g., Sentence Transformers, API)."""

    def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        """Generate dense embedding vectors for a sequence of texts."""
        ...


class Retriever(Protocol):
    """Pluggable chunk retriever (e.g., FAISS, BM25, or hybrid)."""

    def retrieve(
        self,
        query: str,
        top_k: int = 8,
        company_ids: Optional[Sequence[CompanyId]] = None,
    ) -> list[DocumentChunk]:
        """Retrieve top-k relevant DocumentChunk evidence records."""
        ...


class LLMProvider(Protocol):
    """Pluggable LLM client configured via environment variables."""

    def generate(self, system_prompt: str, user_prompt: str) -> str:
        """Generate raw model output from grounded prompt inputs."""
        ...


class RAGEngine(Protocol):
    """AI/RAG module interface consumed by POST /api/ask."""

    def answer_question(self, question: str) -> AskResponse:
        """Answer a natural-language question with verified evidence citations."""
        ...


class FinancialAnalytics(Protocol):
    """Financial analytics module interface consumed by metrics/comparison routes."""

    def get_metrics(
        self,
        company_id: Optional[CompanyId] = None,
        metric: Optional[str] = None,
        fiscal_year: Optional[str] = None,
    ) -> list[FinancialMetric]:
        """Return verified, normalized financial metric records."""
        ...

    def get_comparison(self, metric: str) -> ComparisonResponse:
        """Return a cross-company comparison payload for all three companies."""
        ...
