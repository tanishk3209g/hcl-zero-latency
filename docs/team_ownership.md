# Team Ownership — FinLens AI

Hackathon: HCLTech AI Engineer Hackathon at NIT Kurukshetra  
Repository: `https://github.com/tanishk3209g/hcl-zero-latency`

## Module Ownership Matrix

| Member | Role | Primary Responsibilities | Owned Paths |
| --- | --- | --- | --- |
| **Member 1** | AI/RAG Engineer | Retrieval, embeddings, LLM generation, citation validation, and refusal mechanisms (`"Not found in the reports."`). | `backend/app/retrieval/`, `backend/app/generation/`, `data/indexes/`, `evaluation/` |
| **Member 2** | Document Processing Engineer | PDF extraction, text cleaning, page-aware chunking (1-based physical PDF page + printed page label), table extraction, and document metadata. | `backend/app/ingestion/`, `data/reports/`, `data/processed/` |
| **Member 3** | Financial Analytics Engineer | Financial metric extraction, normalization (fiscal year, units, reporting scope), manual/programmatic verification, and deterministic calculations. | `backend/app/analytics/`, `data/metrics/` |
| **Member 4** | Frontend Engineer | Interactive dashboard, cross-company comparison charts, natural-language question box, grounded answer display, and evidence viewer. | `frontend/` |
| **Member 5** | Backend and QA Engineer | FastAPI application, API contracts, cross-module integration, automated Pytest suites, and documentation coordination. | `backend/app/main.py`, `backend/app/api/`, `backend/app/schemas/`, `backend/tests/`, `docs/`, `README.md`, `REPORT.md` |

## Shared Responsibilities

- **Fiscal Year Alignment**: Verify the latest common fiscal year across Tech Mahindra, HCLTech, and Wipro before processing reports.
- **Contract Stability**: Finalize `docs/api_contracts.md` and `docs/data_contracts.md` before parallel implementation; keep `backend/app/schemas/` as the single source of truth.
- **Failure Logging**: Log any genuine failed experiments, extraction issues, or retrieval pitfalls in `docs/failed_attempts.md` as they occur.
