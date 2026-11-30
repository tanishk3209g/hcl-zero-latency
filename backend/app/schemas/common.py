"""Shared constants, enums, and common response schemas for FinLens AI."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

CompanyId = Literal["techm", "hcltech", "wipro"]

COMPANY_NAMES: dict[str, str] = {
    "techm": "Tech Mahindra",
    "hcltech": "HCLTech",
    "wipro": "Wipro",
}

PROVISIONAL_FISCAL_YEAR = "2025-26"
NOT_FOUND_ANSWER = "Not found in the reports."


class HealthResponse(BaseModel):
    """Response schema for GET /api/health."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["ok"] = "ok"
    service: str = "FinLens AI"


class ErrorResponse(BaseModel):
    """Standardized API error payload for technical or validation failures."""

    model_config = ConfigDict(extra="forbid")

    detail: str = Field(..., min_length=1)
    error_code: str = Field(..., min_length=1)
