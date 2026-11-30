"""Default FinancialAnalytics: reads data/metrics/metrics.json and builds comparisons deterministically.

Member 3 can replace it by exposing `get_analytics() -> FinancialAnalytics` in app/analytics/__init__.py.
"""
from typing import Callable, Optional

from app.schemas import (COMPANY_NAMES, ComparisonDataPoint, ComparisonResponse, FinancialMetric)
from app.schemas.errors import MetricNotFoundError, MetricsNotReadyError

ORDER = ("techm", "hcltech", "wipro")


class FileAnalytics:
    def __init__(self, loader: Callable[[], list], fiscal_year_state: Callable[[], tuple]):
        self._load = loader
        self._fy_state = fiscal_year_state

    def _all(self) -> list:
        recs = self._load()
        if not recs:
            raise MetricsNotReadyError("Verified metrics have not been generated yet (data/metrics/metrics.json).")
        return recs

    def get_metrics(self, company_id: Optional[str] = None, metric: Optional[str] = None,
                    fiscal_year: Optional[str] = None) -> list:
        out = self._all()
        if company_id:
            out = [m for m in out if m.company_id == company_id]
        if metric:
            out = [m for m in out if m.metric == metric]
        if fiscal_year:
            out = [m for m in out if m.fiscal_year == fiscal_year]
        return out

    def get_comparison(self, metric: str) -> ComparisonResponse:
        allrecs = self._all()
        available = sorted({m.metric for m in allrecs})
        recs = [m for m in allrecs if m.metric == metric]
        if not recs:
            raise MetricNotFoundError(f"Unknown metric '{metric}'. Available: {available}")
        fy_state, verified = self._fy_state()
        fys = {m.fiscal_year for m in recs}
        target = fy_state if fy_state in fys else max(fys)
        by_id = {}
        for m in recs:
            if m.fiscal_year == target and m.company_id not in by_id:
                by_id[m.company_id] = m
        ref = next((m for m in by_id.values() if m.value is not None), next(iter(by_id.values())))

        data, issues = [], []
        for cid in ORDER:
            m = by_id.get(cid)
            if m is None:
                data.append(ComparisonDataPoint(company_id=cid, company=COMPANY_NAMES[cid], value=None,
                                                unit=ref.unit, fiscal_year=target, scope=ref.scope,
                                                notes="No verified record for this company."))
                issues.append(f"{COMPANY_NAMES[cid]}: no record")
                continue
            has_value = m.value is not None
            data.append(ComparisonDataPoint(
                company_id=cid, company=m.company, value=m.value, unit=m.unit, fiscal_year=m.fiscal_year,
                scope=m.scope, report_title=m.report_title, pdf_page=m.pdf_page,
                source_excerpt=m.source_excerpt,
                pdf_url=f"/api/reports/{cid}#page={m.pdf_page}" if has_value and m.pdf_page else None,
                notes=m.notes))
            if not has_value:
                issues.append(f"{m.company}: value missing")
            elif not m.pdf_page:
                issues.append(f"{m.company}: value has no pdf_page reference")
        present = [d for d in data if d.value is not None]
        for field, label in (("unit", "units"), ("scope", "reporting scopes"), ("fiscal_year", "fiscal years")):
            vals = {getattr(d, field) for d in present}
            if len(vals) > 1:
                issues.append(f"mixed {label}: {sorted(vals)}")
        return ComparisonResponse(metric=metric, unit=ref.unit, fiscal_year=target,
                                  fiscal_year_verified=verified, comparable=not issues,
                                  comparability_notes="; ".join(issues) or None,
                                  available_metrics=available, data=data)
