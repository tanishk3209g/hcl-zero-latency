"""API contract tests. Run from backend/:  python -m pytest -q
Hermetic tests use tmp dirs; the `real data` tests at the bottom auto-skip until the files exist."""
import json

import pytest
from fastapi.testclient import TestClient

from app import config
from app.api import services
from app.main import app
from app.schemas import (NOT_FOUND_ANSWER, AskResponse, CompaniesResponse, ComparisonResponse, DocumentChunk,
                         ErrorResponse, FinancialMetric, MetricsResponse, SourcesResponse)
from app.schemas.errors import LLMProviderError

client = TestClient(app, raise_server_exceptions=False)


# ---------------------------------------------------------------- fixtures
@pytest.fixture
def tmp_data(tmp_path, monkeypatch):
    for name in ("reports", "processed", "metrics"):
        (tmp_path / name).mkdir()
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "REPORTS_DIR", tmp_path / "reports")
    monkeypatch.setattr(config, "PROCESSED_DIR", tmp_path / "processed")
    monkeypatch.setattr(config, "METRICS_DIR", tmp_path / "metrics")
    monkeypatch.setattr(config, "LOG_DIR", tmp_path / "logs")
    monkeypatch.setattr(config, "MOCK_MODE", False)
    monkeypatch.setattr(config, "STRICT_CITATIONS", False)
    monkeypatch.setitem(services._page_cache, "sig", None)
    return tmp_path


@pytest.fixture
def mock_mode(tmp_data, monkeypatch):
    monkeypatch.setattr(config, "MOCK_MODE", True)


def _use_engine(monkeypatch, fn):
    class E:
        def answer_question(self, q):
            return fn(q)
    monkeypatch.setattr(services, "get_rag_engine", lambda: E())


def _cit(cid="techm", page=5, excerpt="Revenue grew strongly", url=None):
    return {"citation_id": "S1", "company_id": cid, "company": cid, "report_title": "R", "fiscal_year": "2025-26",
            "pdf_page": page, "section": None, "excerpt": excerpt, "pdf_url": url or f"/api/reports/{cid}#page={page}"}


def _is_error(r, status, code):
    assert r.status_code == status, r.text
    body = r.json()
    ErrorResponse.model_validate(body)
    assert body["error_code"] == code


# ---------------------------------------------------------------- health / companies / sources
def test_health_exact():
    assert client.get("/api/health").json() == {"status": "ok", "service": "FinLens AI"}
    r = client.get("/")
    assert r.status_code == 200


def test_companies_and_sources_work_without_any_data(tmp_data):
    c = CompaniesResponse.model_validate(client.get("/api/companies").json())
    assert [x.company_id for x in c.companies] == ["techm", "hcltech", "wipro"]
    assert not any(x.report_available for x in c.companies)
    s = SourcesResponse.model_validate(client.get("/api/sources").json())
    assert s.fiscal_year_verified is False and len(s.sources) == 3


def test_fiscal_year_gate_flag(tmp_data):
    (tmp_data / "metrics" / "fiscal_year.json").write_text(json.dumps({"fiscal_year": "2025-26", "verified": True}))
    assert client.get("/api/sources").json()["fiscal_year_verified"] is True


# ---------------------------------------------------------------- /api/ask error semantics
def test_ask_blank_is_422_invalid_question(tmp_data):
    for q in ("", "   "):
        _is_error(client.post("/api/ask", json={"question": q}), 422, "INVALID_QUESTION")


def test_ask_engine_missing_is_503(tmp_data, monkeypatch):
    def boom():
        raise ImportError("no engine")
    monkeypatch.setattr(services, "_load_engine", boom)
    _is_error(client.post("/api/ask", json={"question": "revenue?"}), 503, "RAG_NOT_READY")


def test_ask_provider_failure_is_502_not_a_fake_refusal(tmp_data, monkeypatch):
    def fn(q):
        raise LLMProviderError()
    _use_engine(monkeypatch, fn)
    _is_error(client.post("/api/ask", json={"question": "x"}), 502, "LLM_PROVIDER_ERROR")


def test_ask_unexpected_exception_is_500(tmp_data, monkeypatch):
    def fn(q):
        raise RuntimeError("boom")
    _use_engine(monkeypatch, fn)
    _is_error(client.post("/api/ask", json={"question": "x"}), 500, "INTERNAL_ERROR")


# ---------------------------------------------------------------- /api/ask grounding enforcement
def test_valid_answer_passes_and_pdf_url_is_normalised(tmp_data, monkeypatch):
    raw = {"answer": "ok", "status": "answered", "citations": [_cit(url="/wrong")], "missing_companies": []}
    _use_engine(monkeypatch, lambda q: raw)
    j = client.post("/api/ask", json={"question": "x"}).json()
    AskResponse.model_validate(j)
    assert j["status"] == "answered" and j["citations"][0]["pdf_url"] == "/api/reports/techm#page=5"


def test_answer_without_citations_becomes_refusal(tmp_data, monkeypatch):
    _use_engine(monkeypatch, lambda q: {"answer": "Revenue was X", "status": "answered", "citations": []})
    j = client.post("/api/ask", json={"question": "x"}).json()
    assert j["status"] == "not_found" and j["answer"] == NOT_FOUND_ANSWER and j["citations"] == []


def test_malformed_engine_output_becomes_refusal(tmp_data, monkeypatch):
    _use_engine(monkeypatch, lambda q: {"oops": 1})
    assert client.post("/api/ask", json={"question": "x"}).json()["status"] == "not_found"


def test_refusal_passes_through(tmp_data, monkeypatch):
    _use_engine(monkeypatch, lambda q: AskResponse(answer=NOT_FOUND_ANSWER, status="not_found",
                                                    citations=[], missing_companies=["techm", "hcltech", "wipro"]))
    j = client.post("/api/ask", json={"question": "x"}).json()
    assert j["status"] == "not_found" and j["citations"] == []


def _write_chunk(tmp_data, text="Revenue grew strongly in the year", cid="techm", page=5):
    chunk = {"chunk_id": f"{cid}_p{page}_c01", "company_id": cid, "company": "C", "report_title": "R",
             "fiscal_year": "2025-26", "pdf_page": page, "printed_page": None, "section": None, "text": text}
    with (tmp_data / "processed" / "chunks.jsonl").open("a") as f:
        f.write(json.dumps(chunk) + "\n")


def test_excerpt_check_reports_but_keeps_by_default(tmp_data, monkeypatch):
    _write_chunk(tmp_data)
    raw = {"answer": "a", "status": "answered", "citations": [_cit(excerpt="NOT on that page")]}
    _use_engine(monkeypatch, lambda q: raw)
    r = client.post("/api/ask", json={"question": "x"})
    assert r.json()["status"] == "answered" and r.headers["X-Citation-Check"] == "0/1"


def test_strict_mode_drops_unverified_citations(tmp_data, monkeypatch):
    _write_chunk(tmp_data)
    monkeypatch.setattr(config, "STRICT_CITATIONS", True)
    raw = {"answer": "a", "status": "answered", "citations": [_cit(excerpt="NOT on that page")]}
    _use_engine(monkeypatch, lambda q: raw)
    assert client.post("/api/ask", json={"question": "x"}).json()["status"] == "not_found"
    good = {"answer": "a", "status": "answered", "citations": [_cit(excerpt="revenue grew strongly ... in the year")]}
    _use_engine(monkeypatch, lambda q: good)
    r = client.post("/api/ask", json={"question": "x"})
    assert r.json()["status"] == "answered" and r.headers["X-Citation-Check"] == "1/1"


# ---------------------------------------------------------------- metrics / comparison
def test_metrics_not_ready_is_503(tmp_data, monkeypatch):
    def boom():
        raise ImportError
    monkeypatch.setattr(services, "_load_analytics", boom)
    _is_error(client.get("/api/metrics"), 503, "METRICS_NOT_READY")


def test_mock_mode_serves_valid_contract_and_flags_itself(mock_mode):
    r = client.get("/api/comparison", params={"metric": "revenue"})
    assert r.headers["X-Mock-Data"] == "1"
    cmp_ = ComparisonResponse.model_validate(r.json())
    assert cmp_.comparable and [d.company_id for d in cmp_.data] == ["techm", "hcltech", "wipro"]
    assert all(d.pdf_url.endswith(f"#page={d.pdf_page}") for d in cmp_.data)
    MetricsResponse.model_validate(client.get("/api/metrics", params={"company_id": "wipro"}).json())
    _is_error(client.get("/api/comparison", params={"metric": "nope"}), 404, "METRIC_NOT_FOUND")
    _is_error(client.get("/api/comparison"), 422, "VALIDATION_ERROR")
    assert client.get("/api/metrics", params={"company_id": "tcs"}).status_code == 422
    assert client.post("/api/ask", json={"question": "Compare partial coverage"}).json()["status"] == "partially_answered"
    assert client.post("/api/ask", json={"question": "What is the share price?"}).json()["status"] == "not_found"


def _metric(cid, value, unit="INR crore", scope="consolidated", fy="2025-26", page=10):
    return {"company_id": cid, "company": cid, "metric": "revenue", "value": value, "unit": unit, "fiscal_year": fy,
            "scope": scope, "report_title": "R", "pdf_page": page, "source_excerpt": "x", "notes": None}


def test_comparison_flags_mismatches_and_missing_pages(tmp_data):
    rows = [_metric("techm", 1.0), _metric("hcltech", 2.0, scope="standalone"), _metric("wipro", 3.0, page=None)]
    (tmp_data / "metrics" / "metrics.json").write_text(json.dumps(rows))
    d = client.get("/api/comparison", params={"metric": "revenue"}).json()
    assert d["comparable"] is False
    assert "mixed reporting scopes" in d["comparability_notes"] and "no pdf_page" in d["comparability_notes"]
    wipro = next(x for x in d["data"] if x["company_id"] == "wipro")
    assert wipro["pdf_url"] is None


def test_comparison_keeps_null_values_null(tmp_data):
    rows = [_metric("techm", None, page=None), _metric("hcltech", 2.0), _metric("wipro", 3.0)]
    (tmp_data / "metrics" / "metrics.json").write_text(json.dumps(rows))
    d = client.get("/api/comparison", params={"metric": "revenue"}).json()
    assert d["data"][0]["value"] is None and d["comparable"] is False


# ---------------------------------------------------------------- reports
def test_report_errors_and_inline_pdf(tmp_data):
    _is_error(client.get("/api/reports/techm"), 404, "REPORT_NOT_FOUND")
    assert client.get("/api/reports/tcs").status_code == 422
    (tmp_data / "reports" / "techm_fy26.pdf").write_bytes(b"%PDF-1.4 test")
    r = client.get("/api/reports/techm")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert r.headers["content-disposition"].startswith("inline")


# ---------------------------------------------------------------- real data gates (skip until files exist)
REAL_METRICS = config.ROOT / "data" / "metrics" / "metrics.json"
REAL_CHUNKS = config.ROOT / "data" / "processed" / "chunks.jsonl"


@pytest.mark.skipif(not REAL_METRICS.exists(), reason="data/metrics/metrics.json not created yet")
def test_real_metrics_are_traceable_and_honest():
    raw = json.loads(REAL_METRICS.read_text(encoding="utf-8"))
    raw = raw.get("metrics", raw) if isinstance(raw, dict) else raw
    recs = [FinancialMetric.model_validate(x) for x in raw]
    assert {r.company_id for r in recs} == {"techm", "hcltech", "wipro"}
    for r in recs:
        assert r.value != 0, f"{r.company_id}/{r.metric}: missing values must be null, never 0"
        if r.value is not None:
            assert r.pdf_page and r.source_excerpt, f"{r.company_id}/{r.metric}: value without page/excerpt"
        assert "MOCK" not in (r.notes or "")


@pytest.mark.skipif(not REAL_CHUNKS.exists(), reason="data/processed/chunks.jsonl not created yet")
def test_real_chunks_follow_contract():
    ids, companies = set(), set()
    for n, line in enumerate(REAL_CHUNKS.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        c = DocumentChunk.model_validate_json(line)
        assert c.chunk_id not in ids, f"duplicate chunk_id {c.chunk_id} (line {n})"
        ids.add(c.chunk_id)
        companies.add(c.company_id)
    assert companies == {"techm", "hcltech", "wipro"}, f"chunks only for {companies}"


@pytest.mark.skipif(not REAL_METRICS.exists(), reason="data/metrics/metrics.json not created yet")
def test_real_comparison_and_status_integration(monkeypatch):
    monkeypatch.setattr(config, "MOCK_MODE", False)
    r = client.get("/api/comparison", params={"metric": "revenue"})
    assert r.status_code == 200
    cmp_ = ComparisonResponse.model_validate(r.json())
    assert cmp_.comparable is True and cmp_.fiscal_year_verified is True
    assert [d.company_id for d in cmp_.data] == ["techm", "hcltech", "wipro"]
    assert all(d.pdf_url and d.pdf_url.endswith(f"#page={d.pdf_page}") for d in cmp_.data)
    assert client.get("/api/comparison", params={"metric": "pat"}).json()["metric"] == "net_profit"
    _is_error(client.get("/api/comparison", params={"metric": "nope"}), 404, "METRIC_NOT_FOUND")
    st = client.get("/api/status").json()
    assert st["fiscal_year_verified"] is True
    assert st["rag_engine"] == "ready"
    assert all(st["pdfs"].values())
