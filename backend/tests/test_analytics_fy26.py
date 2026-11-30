"""Tests for the FinancialAnalyticsImpl module.

Covers:
- Unit normalization to INR crore
- Genuine zero values vs missing (null) values
- Fiscal year consistency
- Reporting scope consistency
- Percentage calculations & deterministic analytics
- Source page accuracy and pdf_url formatting
- ComparisonResponse & FinancialMetric schema validity
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from backend.app.analytics.financial import FinancialAnalyticsImpl
from backend.app.schemas import (
    PROVISIONAL_FISCAL_YEAR,
    ComparisonDataPoint,
    ComparisonResponse,
    FinancialMetric,
)

METRICS_PATH = Path(__file__).resolve().parents[2] / "data" / "metrics" / "metrics.json"


@pytest.fixture(scope="module")
def analytics() -> FinancialAnalyticsImpl:
    return FinancialAnalyticsImpl(metrics_path=METRICS_PATH)


@pytest.fixture(scope="module")
def raw_json() -> dict:
    with METRICS_PATH.open(encoding="utf-8") as fh:
        return json.load(fh)


class TestJsonSchemaIntegrity:
    def test_all_records_parse_as_financial_metric(self, raw_json):
        for entry in raw_json["metrics"]:
            m = FinancialMetric(**entry)
            assert m.company_id in ("hcltech", "wipro", "techm")
            assert len(m.metric) > 0
            assert len(m.unit) > 0

    def test_fiscal_year_is_consistent(self, raw_json):
        for entry in raw_json["metrics"]:
            assert entry["fiscal_year"] == PROVISIONAL_FISCAL_YEAR

    def test_missing_values_are_null_not_zero(self, raw_json):
        null_metrics = [e for e in raw_json["metrics"] if e.get("value") is None]
        assert len(null_metrics) > 0
        techm_employees = next(
            (e for e in raw_json["metrics"]
             if e["company_id"] == "techm" and e["metric"] == "total_employees"),
            None,
        )
        assert techm_employees is not None
        assert techm_employees["value"] is None

    def test_no_fabricated_pdf_pages(self, raw_json):
        for entry in raw_json["metrics"]:
            page = entry.get("pdf_page")
            if page is not None:
                assert isinstance(page, int) and page >= 1


class TestVerifiedNormalizedValues:
    def test_all_revenues_normalized_to_inr_crore(self, analytics):
        revs = analytics.get_metrics(metric="revenue")
        assert {r.company_id for r in revs} == {"hcltech", "wipro", "techm"}
        assert all(r.unit == "INR crore" for r in revs)

    def test_hcltech_revenue_crore(self, analytics):
        r = analytics.get_metrics(company_id="hcltech", metric="revenue")[0]
        assert r.value == pytest.approx(130144.0)
        assert r.pdf_page == 129

    def test_wipro_revenue_crore(self, analytics):
        r = analytics.get_metrics(company_id="wipro", metric="revenue")[0]
        assert r.value == pytest.approx(92809.3)
        assert r.pdf_page == 25

    def test_techm_revenue_crore(self, analytics):
        r = analytics.get_metrics(company_id="techm", metric="revenue")[0]
        assert r.value == pytest.approx(56815.4)
        assert r.pdf_page == 22

    def test_alias_resolution(self, analytics):
        assert analytics.get_metrics(company_id="hcltech", metric="pat")[0].value == pytest.approx(16642.0)
        assert analytics.get_metrics(company_id="wipro", metric="ebit_margin")[0].value == pytest.approx(17.22)
        assert analytics.get_metrics(company_id="hcltech", metric="voluntary_attrition")[0].value == pytest.approx(12.5)


class TestComparisonResponse:
    def test_revenue_comparison_schema_and_pdf_urls(self, analytics):
        resp = analytics.get_comparison("revenue")
        assert isinstance(resp, ComparisonResponse)
        assert resp.unit == "INR crore"
        assert resp.comparable is True
        assert resp.fiscal_year == PROVISIONAL_FISCAL_YEAR
        assert resp.fiscal_year_verified is True
        assert len(resp.data) == 3
        for point in resp.data:
            assert isinstance(point, ComparisonDataPoint)
            assert point.pdf_page is not None
            assert point.pdf_url == f"/api/reports/{point.company_id}#page={point.pdf_page}"

    def test_incomparable_metrics_flagged(self, analytics):
        assert analytics.get_comparison("eps_basic").comparable is False
        assert analytics.get_comparison("revenue_growth").comparable is False
        assert analytics.get_comparison("attrition_rate").comparable is False


class TestDeterministicAnalytics:
    def test_highest_and_lowest_revenue(self, analytics):
        assert analytics.highest("revenue").company_id == "hcltech"
        assert analytics.lowest("revenue").company_id == "techm"

    def test_absolute_and_percentage_difference_revenue(self, analytics):
        diff = analytics.absolute_difference("revenue", "hcltech", "wipro")
        assert diff == pytest.approx(130144.0 - 92809.3, abs=0.05)
        pct = analytics.percentage_difference("revenue", "hcltech", "wipro")
        expected = round(((130144.0 - 92809.3) / 92809.3) * 100, 2)
        assert pct == pytest.approx(expected, abs=0.01)

    def test_incomparable_metric_diff_returns_none(self, analytics):
        assert analytics.absolute_difference("eps_basic", "hcltech", "wipro") is None
        assert analytics.percentage_difference("revenue_growth", "hcltech", "techm") is None

    def test_revenue_per_employee_preserves_citations(self, analytics):
        rpe = analytics.revenue_per_employee("hcltech")
        assert rpe is not None
        assert rpe["value"] == pytest.approx(round(130144.0 / 227181.0, 4))
        assert len(rpe["sources"]) == 2
        assert analytics.revenue_per_employee("techm") is None

    def test_profit_margin_preserves_citations(self, analytics):
        pm = analytics.profit_margin("techm")
        assert pm is not None
        assert pm["value"] == pytest.approx(round((48109.0 / 568154.0) * 100, 2))
        assert len(pm["sources"]) == 2
