"""Question-answering request, citation, and response schemas."""

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .common import CompanyId, NOT_FOUND_ANSWER, PROVISIONAL_FISCAL_YEAR

AnswerStatus = Literal["answered", "partially_answered", "not_found"]


class Citation(BaseModel):
    """Evidence citation derived strictly from retrieved report chunks."""

    model_config = ConfigDict(extra="forbid")

    citation_id: str = Field(..., min_length=1)
    company_id: CompanyId
    company: str = Field(..., min_length=1)
    report_title: str = Field(..., min_length=1)
    fiscal_year: str = PROVISIONAL_FISCAL_YEAR
    pdf_page: int = Field(..., ge=1)
    section: Optional[str] = None
    excerpt: str = Field(..., min_length=1)
    pdf_url: str = Field(..., min_length=1)


class AskRequest(BaseModel):
    """Request payload for POST /api/ask."""

    model_config = ConfigDict(extra="forbid")

    question: str = Field(..., min_length=1)


class AskResponse(BaseModel):
    """Structured response payload for POST /api/ask and RAGEngine.answer_question."""

    model_config = ConfigDict(extra="forbid")

    answer: str = Field(..., min_length=1)
    status: AnswerStatus
    citations: list[Citation] = Field(default_factory=list)
    missing_companies: list[CompanyId] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_grounding_invariants(self) -> "AskResponse":
        """Enforce refusal text and citation invariants by answer status."""
        if self.status == "not_found":
            if self.answer != NOT_FOUND_ANSWER:
                raise ValueError(
                    f"status='not_found' requires answer={NOT_FOUND_ANSWER!r}"
                )
            if self.citations:
                raise ValueError("status='not_found' must have empty citations")
        elif not self.citations:
            raise ValueError(
                f"status={self.status!r} requires at least one retrieved citation"
            )
        return self
