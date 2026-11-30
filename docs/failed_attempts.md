# Failed Attempts Log

Track genuine technical dead ends, failed experiments, extraction issues, and lessons learned during development. Do not fabricate entries.

## Tracking Template

| Date | Owner | Area | What Was Tried | Why It Failed / Observed Issue | Resolution / Next Step |
| --- | --- | --- | --- | --- | --- |
| 2026-11-30 | Member 5 | Backend / Analytics Integration | Wired Member 3's `FinancialAnalyticsImpl` into FastAPI `services.py` and ran `test_api_contract.py` | `app/analytics/__init__.py` did not export `get_analytics()`; `get_comparison()` hardcoded `metrics_path`, missed `MetricNotFoundError` on unknown keys, and 5 non-null entries in `data/metrics/metrics.json` had `pdf_page: null` | Exported `get_analytics()`, added `metrics_loader` + `MetricNotFoundError` + runtime mismatch checks in `FinancialAnalyticsImpl`, and verified exact `pdf_page` values (`12`, `8`, `44`, `114`, `25`) in `chunks.jsonl`; 47/47 pytest tests pass |
| 2026-11-30 | Member 5 | Backend / RAG QA | Wired Member 1's `FinLensRAGEngine` via `get_rag_engine()` and ran `evaluation/run_eval.py` | `generation/exceptions.py` did not subclass `ApiError`, `FY2030`/news/home-address queries passed extractive fallback instead of refusing, and adjacent-sentence reordering in `fallback.py` broke verbatim `excerpt_on_page` check | Mapped `.http_status`/`.error_code` in `main.py`, tightened out-of-scope patterns in `evidence_checker.py`, and preserved original sentence order in `fallback.py` |
| 2026-11-30 | Member 5 | Frontend / Backend Integration | Merged `origin/feature/frontend` and inspected component field bindings against live `/api/metrics`, `/api/comparison`, and `/api/ask` responses | Frontend expected nested `r.source.*`, `r.found`, and `c.snippet` from early mock fixtures instead of flat `FinancialMetric` fields, `null` metric values, `AskResponse.status`, and `Citation.excerpt`/`pdf_url` | Updated `frontend/src/` (`api.js`, `App.jsx`, `config.js`, `MetricChart.jsx`, `MetricTable.jsx`, `QuestionBox.jsx`, `AnswerCard.jsx`, `EvidenceModal.jsx`) to consume exact `docs/api_contracts.md` schemas and handle `null` values cleanly |
