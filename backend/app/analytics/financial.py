"""Deterministic financial analytics implementation for FinLens AI.

Implements the FinancialAnalytics Protocol (backend/app/schemas/interfaces.py).

Data source: data/metrics/metrics.json
All values are manually verified from official annual report PDFs and
normalized to INR crore (for INR monetary metrics).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Callable, Optional

from ..schemas import (
    COMPANY_NAMES,
    PROVISIONAL_FISCAL_YEAR,
    CompanyId,
    ComparisonDataPoint,
    ComparisonResponse,
    FinancialMetric,
)
from ..schemas.errors import MetricNotFoundError, MetricsNotReadyError

# ---------------------------------------------------------------------------
# Default metrics file location — resolved relative to the repo root.
# ---------------------------------------------------------------------------
_REPO_ROOT = Path(__file__).resolve().parents[3]  # …/hcl-zero-latency/
_DEFAULT_METRICS_PATH = _REPO_ROOT / "data" / "metrics" / "metrics.json"

# Canonical aliases so callers using alternative names resolve cleanly.
_METRIC_ALIASES: dict[str, str] = {
    "pat": "net_profit",
    "ebit_margin": "operating_margin",
    "voluntary_attrition": "attrition_rate",
    "revenue_growth_yoy": "revenue_growth",
}


def _resolve_metric_key(metric: str) -> str:
    return _METRIC_ALIASES.get(metric, metric)


def _load_metrics(path: Path) -> list[FinancialMetric]:
    """Load and validate FinancialMetric records from a JSON file."""
    with path.open(encoding="utf-8") as fh:
        raw = json.load(fh)
    records = raw["metrics"] if isinstance(raw, dict) else raw
    return [FinancialMetric(**entry) for entry in records]


# ---------------------------------------------------------------------------
# Comparability metadata for each canonical metric (ComparisonResponse).
# ---------------------------------------------------------------------------
_COMPARABILITY: dict[str, dict] = {
    "revenue": {
        "comparable": True,
        "notes": (
            "All values normalized to INR crore (Wipro ₹928,093 Mn -> ₹92,809.3 Cr; "
            "TechM ₹568,154 Mn -> ₹56,815.4 Cr). Caveats: HCLTech and TechM report under Ind AS, "
            "while Wipro reports primary consolidated financials under IFRS. HCLTech includes "
            "HCLSoftware (₹12,397 Cr, 9.5%), whereas Wipro total consolidated includes ISRE "
            "(IT Services segment revenue is ₹92,115.3 Cr / $10,512 Mn)."
        ),
    },
    "revenue_usd": {
        "comparable": False,
        "notes": (
            "Wipro USD figure ($10,512 Mn) is IT Services segment only (excludes ISRE); "
            "HCLTech (~$14,700 Mn) and TechM ($6,385 Mn) are total consolidated."
        ),
    },
    "ebit": {
        "comparable": True,
        "notes": (
            "All values normalized to INR crore. Caveats: HCLTech (₹22,397 Cr, excl. ₹850 Cr "
            "restructuring) and TechM (₹7,152.5 Cr) are Ind AS consolidated EBIT; Wipro (₹15,864.6 Cr) "
            "is IT Services Segment Results under IFRS (IFRS consolidated operating income is ₹15,125.1 Cr)."
        ),
    },
    "operating_margin": {
        "comparable": True,
        "notes": (
            "Directionally comparable, with definition differences: HCLTech (17.2%, excl. ₹850 Cr "
            "restructuring) and TechM (12.6%) are Ind AS consolidated EBIT margins; Wipro (17.22%) "
            "is IT Services Segment Results margin under IFRS (consolidated IFRS operating margin is 16.30%). "
            "Do not equate EBIT margin with EBITDA margin."
        ),
    },
    "net_profit": {
        "comparable": True,
        "notes": (
            "All values normalized to INR crore. Caveats: HCLTech (₹16,642 Cr reported; ₹17,371 Cr "
            "excl. ₹956 Cr New Labour Codes exceptional item) and TechM (₹4,810.9 Cr) are Ind AS; "
            "Wipro (₹13,197.4 Cr attributable to equity holders; includes ₹2,599 Mn New Labour Codes in G&A) is IFRS."
        ),
    },
    "pat_margin": {
        "comparable": True,
        "notes": (
            "Directionally comparable: HCLTech 12.8% reported (13.3% excl. one-time), "
            "Wipro 14.2% (IFRS), TechM 8.5% (Ind AS)."
        ),
    },
    "revenue_growth": {
        "comparable": False,
        "notes": (
            "Incomparable bases: HCLTech (+11.2%) and TechM (+7.2%) are reported INR revenue growth "
            "(including FX tailwinds); Wipro (-1.6%) is IT Services constant-currency (CC) growth "
            "(Wipro total consolidated INR growth was +4.17%)."
        ),
    },
    "eps_basic": {
        "comparable": False,
        "notes": (
            "EPS is NOT comparable across companies because share counts and face values differ "
            "(HCLTech ₹2/share, Wipro ₹2/share with larger share base, TechM ₹5/share)."
        ),
    },
    "total_employees": {
        "comparable": True,
        "notes": (
            "HCLTech (227,181) reports permanent employees; Wipro (242,156) reports total employees "
            "including HARMAN DTS (acquired Dec 2025). Tech Mahindra exact BRSR headcount is null (unverified)."
        ),
    },
    "attrition_rate": {
        "comparable": False,
        "notes": (
            "Definitions differ: HCLTech (12.5%) is IT Services voluntary attrition (excl. HCLSoftware); "
            "Wipro (15.0%) is voluntary attrition excl. DOP (dependant on parent); TechM is null (unverified)."
        ),
    },
    "free_cash_flow": {
        "comparable": False,
        "notes": (
            "HCLTech FCF is ₹18,553 Cr (107% of net income). Wipro INR crore FCF is null (FCF/NI is 101.4%). "
            "TechM FCF is reported in USD ($616 Mn on p.33); INR crore value is null."
        ),
    },
    "operating_cash_flow": {
        "comparable": True,
        "notes": (
            "HCLTech (₹19,975 Cr) and Wipro (₹14,931.6 Cr, Ind AS consolidated) are normalized to INR crore. "
            "Tech Mahindra is null (cash flow statement not extracted)."
        ),
    },
    "new_deal_tcv": {
        "comparable": False,
        "notes": (
            "Deal TCV definitions are not standardized across peers: HCLTech ($9,323 Mn) and TechM ($3,794 Mn) "
            "report total new deal TCV; Wipro ($7,829 Mn) reports Large Deal TCV separately from Total Bookings ($16.4 Bn)."
        ),
    },
    "dividend_per_share": {
        "comparable": False,
        "notes": (
            "Absolute DPS is not comparable across companies due to differing share counts and face values."
        ),
    },
    "net_worth": {
        "comparable": True,
        "notes": (
            "All values normalized to INR crore. HCLTech (₹75,197 Cr) and TechM (₹29,615.4 Cr) are Ind AS; "
            "Wipro (₹88,787.7 Cr) is IFRS."
        ),
    },
    "geo_usa_share": {
        "comparable": True,
        "notes": (
            "USA share of consolidated revenue: HCLTech 55.5%, Wipro 59.7% (IFRS), TechM null (unverified)."
        ),
    },
}

_DEFAULT_COMPARABILITY = {
    "comparable": True,
    "notes": "See individual metric records for source citations and scope details.",
}


class FinancialAnalyticsImpl:
    """Concrete implementation of the FinancialAnalytics Protocol.

    Loads from verified JSON; all analytics are deterministic
    (no ML/LLM inference). Source citations flow through every result.
    """

    def __init__(
        self,
        metrics_path: Optional[Path] = None,
        metrics_loader: Optional[Callable[[], list[FinancialMetric]]] = None,
        fiscal_year_state: Optional[Callable[[], tuple[str, bool]]] = None,
    ) -> None:
        self._loader = metrics_loader
        self._fy_state = fiscal_year_state
        if metrics_loader is None:
            path = metrics_path or _DEFAULT_METRICS_PATH
            self._metrics: list[FinancialMetric] = _load_metrics(path)
        else:
            self._metrics = []

    def _all_metrics(self) -> list[FinancialMetric]:
        if self._loader is not None:
            recs = self._loader()
            if not recs:
                raise MetricsNotReadyError(
                    "Verified metrics have not been generated yet (data/metrics/metrics.json)."
                )
            return recs
        return self._metrics

    # ------------------------------------------------------------------
    # Protocol implementation
    # ------------------------------------------------------------------

    def get_metrics(
        self,
        company_id: Optional[CompanyId] = None,
        metric: Optional[str] = None,
        fiscal_year: Optional[str] = None,
    ) -> list[FinancialMetric]:
        """Return verified, normalized financial metric records."""
        results = self._all_metrics()
        if company_id is not None:
            results = [m for m in results if m.company_id == company_id]
        if metric is not None:
            canonical = _resolve_metric_key(metric)
            results = [m for m in results if m.metric == canonical]
        if fiscal_year is not None:
            results = [m for m in results if m.fiscal_year == fiscal_year]
        return results

    def get_comparison(self, metric: str) -> ComparisonResponse:
        """Return a cross-company comparison payload for frontend chart rendering."""
        all_metrics = self._all_metrics()
        canonical = _resolve_metric_key(metric)
        metric_records = {m.company_id: m for m in all_metrics if m.metric == canonical}
        available = sorted({m.metric for m in all_metrics})
        if not metric_records:
            raise MetricNotFoundError(f"Unknown metric '{metric}'. Available: {available}")

        units = {m.unit for m in metric_records.values()}
        display_unit = units.pop() if len(units) == 1 else "mixed — see notes"

        comparability = _COMPARABILITY.get(canonical, _DEFAULT_COMPARABILITY)
        fy_value, fy_verified = (
            self._fy_state() if self._fy_state is not None else (PROVISIONAL_FISCAL_YEAR, True)
        )

        all_company_ids: list[CompanyId] = ["techm", "hcltech", "wipro"]
        data_points: list[ComparisonDataPoint] = []
        runtime_issues: list[str] = []

        for cid in all_company_ids:
            if cid in metric_records:
                rec = metric_records[cid]
                has_value = rec.value is not None
                pdf_url = (
                    f"/api/reports/{rec.company_id}#page={rec.pdf_page}"
                    if has_value and rec.pdf_page is not None
                    else None
                )
                data_points.append(
                    ComparisonDataPoint(
                        company_id=rec.company_id,
                        company=rec.company,
                        value=rec.value,
                        unit=rec.unit,
                        fiscal_year=rec.fiscal_year,
                        scope=rec.scope,
                        report_title=rec.report_title,
                        pdf_page=rec.pdf_page,
                        source_excerpt=rec.source_excerpt,
                        pdf_url=pdf_url,
                        notes=rec.notes,
                    )
                )
                if not has_value:
                    runtime_issues.append(f"{rec.company}: value missing")
                elif rec.pdf_page is None:
                    runtime_issues.append(f"{rec.company}: value has no pdf_page reference")
            else:
                data_points.append(
                    ComparisonDataPoint(
                        company_id=cid,
                        company=COMPANY_NAMES[cid],
                        value=None,
                        unit=display_unit,
                        fiscal_year=fy_value,
                        scope="consolidated",
                        notes=f"No verified data for metric '{canonical}' for {COMPANY_NAMES[cid]}.",
                    )
                )
                runtime_issues.append(f"{COMPANY_NAMES[cid]}: no record")

        present = [d for d in data_points if d.value is not None]
        for field, label in (("unit", "units"), ("scope", "reporting scopes"), ("fiscal_year", "fiscal years")):
            vals = {getattr(d, field) for d in present}
            if len(vals) > 1:
                runtime_issues.append(f"mixed {label}: {sorted(vals)}")

        comparable = bool(comparability["comparable"]) and not runtime_issues
        notes = comparability["notes"]
        if runtime_issues:
            runtime_note = "; ".join(runtime_issues)
            notes = f"{runtime_note}. {notes}" if notes else runtime_note

        return ComparisonResponse(
            metric=canonical,
            unit=display_unit,
            fiscal_year=fy_value,
            fiscal_year_verified=fy_verified,
            comparable=comparable,
            comparability_notes=notes,
            available_metrics=available,
            data=data_points,
        )

    # ------------------------------------------------------------------
    # Phase 3: Deterministic analytics helpers
    # ------------------------------------------------------------------

    def highest(self, metric: str) -> Optional[ComparisonDataPoint]:
        """Return the company with the highest non-null value for a metric."""
        points = [p for p in self.get_comparison(metric).data if p.value is not None]
        if not points:
            return None
        return max(points, key=lambda p: p.value)  # type: ignore[arg-type]

    def lowest(self, metric: str) -> Optional[ComparisonDataPoint]:
        """Return the company with the lowest non-null value for a metric."""
        points = [p for p in self.get_comparison(metric).data if p.value is not None]
        if not points:
            return None
        return min(points, key=lambda p: p.value)  # type: ignore[arg-type]

    def absolute_difference(
        self, metric: str, company_a: CompanyId, company_b: CompanyId
    ) -> Optional[float]:
        """Absolute difference of a comparable metric between two companies (A - B)."""
        comp = self.get_comparison(metric)
        if not comp.comparable:
            return None
        values: dict[str, Optional[float]] = {p.company_id: p.value for p in comp.data}
        a, b = values.get(company_a), values.get(company_b)
        if a is None or b is None:
            return None
        return round(a - b, 2)

    def percentage_difference(
        self, metric: str, company_a: CompanyId, company_b: CompanyId
    ) -> Optional[float]:
        """Percentage difference ((A - B) / |B|) * 100 for a comparable metric."""
        comp = self.get_comparison(metric)
        if not comp.comparable:
            return None
        values: dict[str, Optional[float]] = {p.company_id: p.value for p in comp.data}
        a, b = values.get(company_a), values.get(company_b)
        if a is None or b is None or b == 0:
            return None
        return round(((a - b) / abs(b)) * 100, 2)

    def revenue_per_employee(self, company_id: CompanyId) -> Optional[dict]:
        """Compute revenue per employee in INR crore/employee with source citations."""
        rev_records = self.get_metrics(company_id=company_id, metric="revenue")
        emp_records = self.get_metrics(company_id=company_id, metric="total_employees")
        if not rev_records or not emp_records:
            return None
        rev_rec, emp_rec = rev_records[0], emp_records[0]
        if rev_rec.value is None or emp_rec.value is None or emp_rec.value == 0:
            return None
        return {
            "company_id": company_id,
            "value": round(rev_rec.value / emp_rec.value, 4),
            "unit": "INR crore/employee",
            "sources": [
                {"metric": "revenue", "pdf_page": rev_rec.pdf_page, "report_title": rev_rec.report_title},
                {"metric": "total_employees", "pdf_page": emp_rec.pdf_page, "report_title": emp_rec.report_title},
            ],
        }

    def profit_margin(
        self, company_id: CompanyId, pat_metric: str = "net_profit", rev_metric: str = "revenue"
    ) -> Optional[dict]:
        """Compute PAT margin as (net_profit / revenue) * 100 with source citations."""
        pat_records = self.get_metrics(company_id=company_id, metric=pat_metric)
        rev_records = self.get_metrics(company_id=company_id, metric=rev_metric)
        if not pat_records or not rev_records:
            return None
        pat_rec, rev_rec = pat_records[0], rev_records[0]
        if pat_rec.value is None or rev_rec.value is None or rev_rec.value == 0:
            return None
        return {
            "company_id": company_id,
            "value": round((pat_rec.value / rev_rec.value) * 100, 2),
            "unit": "%",
            "sources": [
                {"metric": pat_rec.metric, "pdf_page": pat_rec.pdf_page, "report_title": pat_rec.report_title},
                {"metric": rev_rec.metric, "pdf_page": rev_rec.pdf_page, "report_title": rev_rec.report_title},
            ],
        }
