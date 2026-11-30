"""All /api routes (docs/api_contracts.md). Thin: validation + wiring; logic lives in services.py."""
import time
from typing import Optional

from fastapi import APIRouter, Query, Response
from fastapi.responses import FileResponse

from app.api import services
from app.schemas import (AskRequest, AskResponse, CompaniesResponse, CompanyId, CompanySummary,
                         ComparisonResponse, HealthResponse, MetricsResponse, SourcesResponse)
from app.schemas.errors import InvalidQuestionError, ReportNotFoundError

router = APIRouter(prefix="/api")


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse()


@router.get("/status")
def status() -> dict:
    """Integration dashboard for the team: what is wired, what is missing. Not part of the frontend contract."""
    return services.status()


@router.get("/companies", response_model=CompaniesResponse)
def companies() -> CompaniesResponse:
    fy, verified = services.fiscal_year_state()
    return CompaniesResponse(
        fiscal_year_verified=verified, provisional_fiscal_year=fy,
        companies=[CompanySummary(company_id=s.company_id, company=s.company, report_title=s.report_title,
                                  fiscal_year=s.fiscal_year, report_available=s.pdf_available, pdf_url=s.pdf_url)
                   for s in services.load_sources()])


@router.get("/metrics", response_model=MetricsResponse)
def metrics(company_id: Optional[CompanyId] = None, metric: Optional[str] = None,
            fiscal_year: Optional[str] = None) -> MetricsResponse:
    items = services.get_analytics().get_metrics(company_id=company_id, metric=metric, fiscal_year=fiscal_year)
    fy, verified = services.fiscal_year_state()
    return MetricsResponse(fiscal_year=fiscal_year or fy, fiscal_year_verified=verified,
                           count=len(items), metrics=items)


@router.get("/comparison", response_model=ComparisonResponse)
def comparison(metric: str = Query(..., min_length=1)) -> ComparisonResponse:
    return services.get_analytics().get_comparison(metric.strip())


@router.post("/ask", response_model=AskResponse)
def ask(req: AskRequest, response: Response) -> AskResponse:
    question = req.question.strip()
    if not question:
        raise InvalidQuestionError()
    engine = services.get_rag_engine()
    t0 = time.time()
    raw = engine.answer_question(question)  # ApiError subclasses propagate as proper HTTP errors
    resp, info = services.enforce_ask_contract(raw)
    response.headers["X-Citation-Check"] = info["verified"]
    services.log_ask(question, raw, resp, info, time.time() - t0)
    return resp


@router.get("/sources", response_model=SourcesResponse)
def sources() -> SourcesResponse:
    _, verified = services.fiscal_year_state()
    return SourcesResponse(fiscal_year_verified=verified, sources=services.load_sources())


@router.get("/reports/{company_id}")
def report(company_id: CompanyId) -> FileResponse:
    path = services.report_path(company_id)
    if not path.is_file():
        raise ReportNotFoundError(f"{path.name} not found under data/reports/.")
    return FileResponse(path, media_type="application/pdf", filename=path.name, content_disposition_type="inline")
