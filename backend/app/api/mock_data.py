"""Obviously-fake fixtures for MOCK_MODE=1 (frontend development only - never demo these)."""
from app.schemas import COMPANY_NAMES, NOT_FOUND_ANSWER, AskResponse, Citation, FinancialMetric

ORDER = ("techm", "hcltech", "wipro")
_FAKE = {
    "revenue": ("INR crore", (11111.0, 22222.0, 33333.0)),
    "headcount": ("employees", (44444.0, 55555.0, 66666.0)),
}
_REFUSE = ("share price", "stock price", "invest", "predict", "forecast", "next year",
           "fy2030", "news", "home address")


def mock_metrics() -> list:
    rows = []
    for metric, (unit, vals) in _FAKE.items():
        for i, (cid, val) in enumerate(zip(ORDER, vals)):
            rows.append(FinancialMetric(
                company_id=cid, company=COMPANY_NAMES[cid], metric=metric, value=val, unit=unit,
                fiscal_year="2025-26", scope="consolidated", report_title="MOCK REPORT",
                pdf_page=10 + i, source_excerpt="MOCK EXCERPT - not from any report",
                notes="MOCK DATA - fake values for UI development"))
    return rows


def _cit(cid: str, n: int) -> Citation:
    return Citation(citation_id=f"S{n}", company_id=cid, company=COMPANY_NAMES[cid],
                    report_title="MOCK REPORT", fiscal_year="2025-26", pdf_page=10 + n, section=None,
                    excerpt="MOCK EXCERPT - not from any report", pdf_url=f"/api/reports/{cid}#page={10 + n}")


class MockRAG:
    def answer_question(self, question: str) -> AskResponse:
        q = question.lower()
        if any(h in q for h in _REFUSE):
            return AskResponse(answer=NOT_FOUND_ANSWER, status="not_found", citations=[],
                               missing_companies=list(ORDER))
        if "partial" in q:
            return AskResponse(answer="MOCK partial answer (only Tech Mahindra covered).",
                               status="partially_answered", citations=[_cit("techm", 1)],
                               missing_companies=["hcltech", "wipro"])
        return AskResponse(answer="MOCK answer - fake text for UI development.", status="answered",
                           citations=[_cit(c, i + 1) for i, c in enumerate(ORDER)], missing_companies=[])
