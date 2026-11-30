# Team Ownership — FinLens AI

Hackathon: HCLTech AI Engineer Hackathon at NIT Kurukshetra  
Repository: `https://github.com/tanishk3209g/hcl-zero-latency`

## Module Ownership & Interface Matrix

| Member | Role | Primary Responsibilities | Owned Paths | Interface Contract |
| --- | --- | --- | --- | --- |
| **Member 1** | AI/RAG Engineer | Retrieval, embeddings, LLM generation, citation validation, and refusal mechanisms (`"Not found in the reports."`). | `backend/app/retrieval/`, `backend/app/generation/`, `data/indexes/`, `evaluation/` | Implements `EmbeddingProvider`, `Retriever`, `LLMProvider`, and `RAGEngine.answer_question(question: str) -> AskResponse` |
| **Member 2** | Document Processing Engineer | PDF extraction, text cleaning, page-aware chunking (1-based `pdf_page` + optional `printed_page`/`section`), table extraction, and source metadata. | `backend/app/ingestion/`, `data/reports/`, `data/processed/` | Implements `PDFExtractor` and `DocumentIngestor` producing `DocumentChunk` JSONL and `SourceRecord` metadata |
| **Member 3** | Financial Analytics Engineer | Financial metric extraction, normalization (fiscal year, units, scope), verification, and deterministic comparisons. | `backend/app/analytics/`, `data/metrics/` | Implements `FinancialAnalytics` (`get_metrics(...) -> list[FinancialMetric]`, `get_comparison(metric: str) -> ComparisonResponse`) |
| **Member 4** | Frontend Engineer | Interactive dashboard, Recharts comparison charts, natural-language question box, grounded answer display, and PDF evidence viewer. | `frontend/` | Consumes `GET /api/companies`, `GET /api/metrics`, `GET /api/comparison`, `POST /api/ask`, `GET /api/sources`, `GET /api/reports/{company_id}` |
| **Member 5** | Backend and QA Engineer | FastAPI routing, error handling, contract enforcement, module wiring, Pytest suites, and documentation coordination. | `backend/app/main.py`, `backend/app/api/`, `backend/app/schemas/`, `backend/tests/`, `docs/`, `README.md`, `REPORT.md` | Owns FastAPI endpoints, `backend/app/schemas/`, and contract conformance tests |

## Parallel Development Rules

1. **Contract-First Integration:** All modules communicate exclusively through the schemas and `Protocol` interfaces in [`backend/app/schemas/`](../backend/app/schemas/__init__.py) and the specs in [`docs/data_contracts.md`](data_contracts.md) and [`docs/api_contracts.md`](api_contracts.md). Do not break field names, types, or error semantics without team-wide agreement.
2. **Fiscal Year Verification Gate:** `"2025-26"` is provisional. Before extraction or indexing begins, verify the latest common fiscal year across `techm_fy26.pdf`, `hcltech_fy26.pdf`, and `wipro_fy26.pdf` and update the source register accordingly.
3. **Zero Fabrication Policy:** Never fabricate financial values (missing values must be `null`, never `0`), printed page numbers, section titles, or citations.
4. **Failure Logging:** Log any genuine failed experiments, extraction issues, or retrieval pitfalls in [`docs/failed_attempts.md`](failed_attempts.md) as they occur.
