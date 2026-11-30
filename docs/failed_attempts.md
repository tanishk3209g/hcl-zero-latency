# Failed Attempts Log

Track genuine technical dead ends, failed experiments, extraction issues, and lessons learned during development. Do not fabricate entries.

## Tracking Template

| Date | Owner | Area | What Was Tried | Why It Failed / Observed Issue | Resolution / Next Step |
| --- | --- | --- | --- | --- | --- |
| 2026-11-30 | Member 5 | Backend / Analytics Integration | Wired Member 3's `FinancialAnalyticsImpl` into FastAPI `services.py` and ran `test_api_contract.py` | `app/analytics/__init__.py` did not export `get_analytics()`; `get_comparison()` hardcoded `metrics_path`, missed `MetricNotFoundError` on unknown keys, and 5 non-null entries in `data/metrics/metrics.json` had `pdf_page: null` | Exported `get_analytics()`, added `metrics_loader` + `MetricNotFoundError` + runtime mismatch checks in `FinancialAnalyticsImpl`, and verified exact `pdf_page` values (`12`, `8`, `44`, `114`, `25`) in `chunks.jsonl`; 47/47 pytest tests pass |
