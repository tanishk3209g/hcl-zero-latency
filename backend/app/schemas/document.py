"""Document chunk, company metadata, and source register schemas."""

from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from .common import CompanyId, PROVISIONAL_FISCAL_YEAR


class DocumentChunk(BaseModel):
    """Page-aware chunk contract persisted as one JSON object per JSONL line.

    Uses one-based physical PDF page numbers (`pdf_page >= 1`). Printed page
    labels and section headers must never be fabricated when unavailable.
    """

    model_config = ConfigDict(extra="forbid")

    chunk_id: str = Field(..., min_length=1)
    company_id: CompanyId
    company: str = Field(..., min_length=1)
    report_title: str = Field(..., min_length=1)
    fiscal_year: str = Field(..., min_length=1)
    pdf_page: int = Field(..., ge=1)
    printed_page: Optional[str] = None
    section: Optional[str] = None
    text: str = Field(..., min_length=1)


class CompanySummary(BaseModel):
    """Company overview entry returned by GET /api/companies."""

    model_config = ConfigDict(extra="forbid")

    company_id: CompanyId
    company: str = Field(..., min_length=1)
    report_title: Optional[str] = None
    fiscal_year: str = PROVISIONAL_FISCAL_YEAR
    report_available: bool = False
    pdf_url: str = Field(..., min_length=1)


class CompaniesResponse(BaseModel):
    """Response schema for GET /api/companies."""

    model_config = ConfigDict(extra="forbid")

    fiscal_year_verified: bool = False
    provisional_fiscal_year: str = PROVISIONAL_FISCAL_YEAR
    companies: list[CompanySummary]


class SourceRecord(BaseModel):
    """Official annual report source register entry returned by GET /api/sources."""

    model_config = ConfigDict(extra="forbid")

    company_id: CompanyId
    company: str = Field(..., min_length=1)
    report_title: Optional[str] = None
    fiscal_year: str = PROVISIONAL_FISCAL_YEAR
    official_url: Optional[str] = None
    download_date: Optional[str] = None
    pdf_filename: str = Field(..., min_length=1)
    total_pdf_pages: Optional[int] = Field(default=None, ge=1)
    pdf_available: bool = False
    pdf_url: str = Field(..., min_length=1)


class SourcesResponse(BaseModel):
    """Response schema for GET /api/sources."""

    model_config = ConfigDict(extra="forbid")

    fiscal_year_verified: bool = False
    sources: list[SourceRecord]
