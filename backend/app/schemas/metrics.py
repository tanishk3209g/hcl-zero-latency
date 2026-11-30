"""Normalized financial metric and cross-company comparison schemas."""

from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from .common import CompanyId, PROVISIONAL_FISCAL_YEAR


class FinancialMetric(BaseModel):
    """Verified financial metric contract.

    Missing values must be `None` (`null` in JSON), never `0`.
    """

    model_config = ConfigDict(extra="forbid")

    company_id: CompanyId
    company: str = Field(..., min_length=1)
    metric: str = Field(..., min_length=1)
    value: Optional[float] = None
    unit: str = Field(..., min_length=1)
    fiscal_year: str = PROVISIONAL_FISCAL_YEAR
    scope: str = Field(..., min_length=1)
    report_title: str = Field(..., min_length=1)
    pdf_page: Optional[int] = Field(default=None, ge=1)
    source_excerpt: Optional[str] = None
    notes: Optional[str] = None


class MetricsResponse(BaseModel):
    """Response schema for GET /api/metrics."""

    model_config = ConfigDict(extra="forbid")

    fiscal_year: str = PROVISIONAL_FISCAL_YEAR
    fiscal_year_verified: bool = False
    count: int = Field(..., ge=0)
    metrics: list[FinancialMetric]


class ComparisonDataPoint(BaseModel):
    """Single company bar/series point for frontend comparison charts."""

    model_config = ConfigDict(extra="forbid")

    company_id: CompanyId
    company: str = Field(..., min_length=1)
    value: Optional[float] = None
    unit: str = Field(..., min_length=1)
    fiscal_year: str = PROVISIONAL_FISCAL_YEAR
    scope: str = Field(..., min_length=1)
    report_title: Optional[str] = None
    pdf_page: Optional[int] = Field(default=None, ge=1)
    source_excerpt: Optional[str] = None
    pdf_url: Optional[str] = None
    notes: Optional[str] = None


class ComparisonResponse(BaseModel):
    """Response schema for GET /api/comparison?metric=..."""

    model_config = ConfigDict(extra="forbid")

    metric: str = Field(..., min_length=1)
    unit: str = Field(..., min_length=1)
    fiscal_year: str = PROVISIONAL_FISCAL_YEAR
    fiscal_year_verified: bool = False
    comparable: bool = True
    comparability_notes: Optional[str] = None
    available_metrics: list[str] = Field(default_factory=list)
    data: list[ComparisonDataPoint]
