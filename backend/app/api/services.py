"""Wiring + contract enforcement between FastAPI routes and the other members' modules.

Module hooks (all optional until the owner delivers):
  Member 1: app/generation/__init__.py  ->  get_rag_engine() -> RAGEngine
  Member 3: app/analytics/__init__.py   ->  get_analytics()  -> FinancialAnalytics   (else file-based default)
  Member 2: files only                  ->  data/processed/chunks.jsonl (+ optional data/metrics/sources.json)
"""
import json
import logging
import re
import time
from functools import lru_cache
from pathlib import Path
from typing import Optional

from pydantic import ValidationError

from app import config
from app.api import mock_data
from app.api.file_analytics import FileAnalytics
from app.schemas import (COMPANY_NAMES, NOT_FOUND_ANSWER, PROVISIONAL_FISCAL_YEAR, AskResponse, Citation,
                         FinancialMetric, SourceRecord)
from app.schemas.errors import ApiError, RAGNotReadyError

log = logging.getLogger("finlens")
ORDER = ("techm", "hcltech", "wipro")


def _read_json(path: Path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip().lower()


# ---------------------------------------------------------------- fiscal-year gate
def fiscal_year_state() -> tuple:
    """(fiscal_year, verified). Flip `verified` in data/metrics/fiscal_year.json after checking all 3 PDFs."""
    d = _read_json(config.METRICS_DIR / "fiscal_year.json", {}) or {}
    return d.get("fiscal_year", PROVISIONAL_FISCAL_YEAR), bool(d.get("verified", False))


# ---------------------------------------------------------------- sources / reports
def load_sources() -> list:
    data = None
    for p in (config.METRICS_DIR / "sources.json", config.PROCESSED_DIR / "sources.json"):
        if p.exists():
            data = _read_json(p, [])
            break
    if isinstance(data, dict):
        data = data.get("sources", [])
    by_id = {}
    for item in data or []:
        try:
            rec = SourceRecord.model_validate(item)
            by_id[rec.company_id] = rec
        except ValidationError as e:
            log.warning("ignoring invalid source record: %s", str(e)[:200])
    fy, _ = fiscal_year_state()
    out = []
    for cid in ORDER:
        rec = by_id.get(cid) or SourceRecord(company_id=cid, company=COMPANY_NAMES[cid], fiscal_year=fy,
                                             pdf_filename=config.DEFAULT_PDF_FILENAMES[cid],
                                             pdf_url=f"/api/reports/{cid}")
        safe_name = Path(rec.pdf_filename).name
        out.append(rec.model_copy(update={"pdf_filename": safe_name,
                                          "pdf_available": (config.REPORTS_DIR / safe_name).is_file()}))
    return out


def report_path(company_id: str) -> Path:
    src = next(s for s in load_sources() if s.company_id == company_id)
    return config.REPORTS_DIR / src.pdf_filename


# ---------------------------------------------------------------- metrics / analytics
def load_metrics_file() -> list:
    data = _read_json(config.METRICS_DIR / "metrics.json", None)
    if data is None:
        return []
    if isinstance(data, dict):
        data = data.get("metrics", [])
    out = []
    for i, item in enumerate(data):
        try:
            out.append(FinancialMetric.model_validate(item))
        except ValidationError as e:
            raise ApiError(f"data/metrics/metrics.json record {i} violates the contract: {str(e)[:300]}",
                           status_code=500, error_code="METRICS_INVALID") from e
    return out


@lru_cache(maxsize=1)
def _load_analytics():
    from app.analytics import get_analytics as factory  # Member 3 (optional)
    return factory()


def get_analytics():
    if config.MOCK_MODE:
        return FileAnalytics(mock_data.mock_metrics, fiscal_year_state)
    try:
        return _load_analytics()
    except ImportError:
        return FileAnalytics(load_metrics_file, fiscal_year_state)


# ---------------------------------------------------------------- RAG engine
@lru_cache(maxsize=1)
def _load_engine():
    from app.generation import get_rag_engine as factory  # Member 1
    return factory()


def get_rag_engine():
    if config.MOCK_MODE:
        return mock_data.MockRAG()
    try:
        return _load_engine()
    except ImportError as e:
        raise RAGNotReadyError(f"RAG engine not available yet: {e}") from e


# ---------------------------------------------------------------- citation verification
_page_cache = {"sig": None, "idx": {}}


def page_index() -> dict:
    """(company_id, pdf_page) -> normalised page text, rebuilt from data/processed/*chunks*.jsonl."""
    files = sorted(config.PROCESSED_DIR.glob("*chunks*.jsonl")) if config.PROCESSED_DIR.exists() else []
    sig = tuple((f.name, f.stat().st_mtime) for f in files)
    if sig != _page_cache["sig"]:
        idx = {}
        for f in files:
            with f.open(encoding="utf-8") as fh:
                for line in fh:
                    if not line.strip():
                        continue
                    try:
                        c = json.loads(line)
                        key = (c["company_id"], int(c["pdf_page"]))
                        idx[key] = idx.get(key, "") + " " + _norm(c["text"])
                    except (ValueError, KeyError, TypeError):
                        continue
        _page_cache.update(sig=sig, idx=idx)
    return _page_cache["idx"]


def excerpt_on_page(c: Citation) -> Optional[bool]:
    """True/False if checkable, None when no chunks file exists."""
    idx = page_index()
    if not idx:
        return None
    text = idx.get((c.company_id, c.pdf_page))
    if text is None:
        return False
    parts = [p for p in re.split(r"\.\.\.|\u2026", c.excerpt) if _norm(p)]
    return bool(parts) and all(_norm(p) in text for p in parts)


def not_found_response() -> AskResponse:
    return AskResponse(answer=NOT_FOUND_ANSWER, status="not_found", citations=[], missing_companies=list(ORDER))


def enforce_ask_contract(raw) -> tuple:
    """Last line of defence on whatever the RAG engine returned. Returns (AskResponse, info)."""
    info = {"fixed": None, "verified": "unchecked"}
    try:
        data = raw.model_dump() if hasattr(raw, "model_dump") else raw
        resp = AskResponse.model_validate(data)  # re-runs the grounding invariants
    except Exception as e:  # malformed engine output -> safest honest answer
        info["fixed"] = f"invalid engine output: {str(e)[:200]}"
        return not_found_response(), info
    if resp.status == "not_found":
        return resp, info
    cits = [c.model_copy(update={"pdf_url": f"/api/reports/{c.company_id}#page={c.pdf_page}"})
            for c in resp.citations]
    if not config.MOCK_MODE:
        checks = [excerpt_on_page(c) for c in cits]
        if any(x is not None for x in checks):
            info["verified"] = f"{sum(1 for x in checks if x)}/{len(checks)}"
        if config.STRICT_CITATIONS:
            keep = [c for c, x in zip(cits, checks) if x is not False]
            if len(keep) != len(cits):
                info["fixed"] = "dropped citations whose excerpt is not on the cited page"
            if not keep:
                return not_found_response(), info
            cits = keep
    return resp.model_copy(update={"citations": cits}), info


def log_ask(question: str, raw, resp: AskResponse, info: dict, secs: float) -> None:
    try:
        config.LOG_DIR.mkdir(exist_ok=True)
        rec = {"ts": time.strftime("%H:%M:%S"), "q": question, "secs": round(secs, 2), "info": info,
               "raw": raw.model_dump() if hasattr(raw, "model_dump") else raw, "final": resp.model_dump()}
        with (config.LOG_DIR / "ask_log.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
    except Exception:
        pass


# ---------------------------------------------------------------- integration status (not part of the contract)
def status() -> dict:
    fy, verified = fiscal_year_state()
    try:
        get_rag_engine()
        rag = "ready"
    except ApiError as e:
        rag = f"{e.error_code}: {e.detail}"
    except Exception as e:
        rag = f"error: {e!r}"
    try:
        n = len(get_analytics().get_metrics())
        analytics = f"ready ({n} metric records)"
    except ApiError as e:
        analytics = f"{e.error_code}: {e.detail}"
    except Exception as e:
        analytics = f"error: {e!r}"
    return {
        "mock_mode": config.MOCK_MODE, "strict_citations": config.STRICT_CITATIONS,
        "fiscal_year": fy, "fiscal_year_verified": verified,
        "pdfs": {s.company_id: s.pdf_available for s in load_sources()},
        "chunk_pages_indexed": len(page_index()),
        "rag_engine": rag, "analytics": analytics,
    }
