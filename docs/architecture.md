# FinLens AI — Architecture

## Overview

FinLens AI is an evidence-grounded financial analytics and AI question-answering platform built over the official annual reports of three Indian IT services companies:

- **Tech Mahindra** (`company_id`: `techm`)
- **HCLTech** (`company_id`: `hcltech`)
- **Wipro** (`company_id`: `wipro`)

All factual answers and comparative financial metrics must trace directly to the official annual report PDFs without external knowledge or fabricated data.

## Core Pipelines

### 1. Evidence-Grounded Question Answering (RAG)

```text
Annual Report PDFs
    -> Document Processing (PDF files -> page-aware JSONL chunks)
    -> Retrieval (pluggable semantic/lexical/hybrid retriever)
    -> Grounded Answer Generation (pluggable LLM provider)
    -> Citation Validation (verified evidence only; strict refusal)
    -> FastAPI (POST /api/ask)
    -> Frontend Question Box & Evidence Viewer
```

### 2. Verified Financial Analytics & Comparison

```text
Annual Report PDFs
    -> Verified Financial Metrics (verified report data -> normalized JSON metrics)
    -> Deterministic Comparison Service (get_comparison(metric))
    -> FastAPI (GET /api/metrics, GET /api/comparison)
    -> Comparison Charts (Recharts)
```

## Module Interfaces & Boundaries

Stable interfaces are defined using Pydantic models and `typing.Protocol` contracts under [`backend/app/schemas/`](../backend/app/schemas/__init__.py) (specifically [`interfaces.py`](../backend/app/schemas/interfaces.py)):

1. **Document Ingestion (`backend/app/ingestion/`):**
   - **Boundary:** Official PDF files (`data/reports/`) → page-aware JSONL chunks (`data/processed/chunks.jsonl`).
   - **Interfaces:** `PDFExtractor.extract_pages(pdf_path)` and `DocumentIngestor.ingest_report(pdf_path, source) -> list[DocumentChunk]`.
   - **Contract:** Every chunk uses 1-based `pdf_page >= 1`, preserves `printed_page` and `section` only when reliably present (otherwise `null`), and never fabricates metadata.
2. **Financial Analytics (`backend/app/analytics/`):**
   - **Boundary:** Verified report data → normalized JSON metrics (`data/metrics/`).
   - **Interfaces:**
     - `FinancialAnalytics.get_metrics(company_id, metric, fiscal_year) -> list[FinancialMetric]`
     - `FinancialAnalytics.get_comparison(metric: str) -> ComparisonResponse`
   - **Contract:** Missing values are `null` (never `0`), units and reporting scopes are normalized or explicitly annotated, and every numeric value carries its 1-based `pdf_page` and `source_excerpt`.
3. **AI / RAG Engine (`backend/app/retrieval/`, `backend/app/generation/`):**
   - **Boundary:** User question string → structured `AskResponse` with verified citations or `"Not found in the reports."`.
   - **Interfaces:**
     - `EmbeddingProvider.embed_texts(texts)`
     - `Retriever.retrieve(query, top_k, company_ids) -> list[DocumentChunk]`
     - `LLMProvider.generate(system_prompt, user_prompt) -> str`
     - `RAGEngine.answer_question(question: str) -> AskResponse`
   - **Contract:** Citations are constructed from retrieved `DocumentChunk` records (never generated freehand by the LLM). Technical failures raise exceptions mapped to HTTP `4xx`/`5xx` errors rather than returning `status: "not_found"`.
4. **Backend API (`backend/app/api/`, `backend/app/main.py`):**
   - **Boundary:** Connects ingestion artifacts, `FinancialAnalytics`, `RAGEngine`, and `data/reports/` PDFs via FastAPI endpoints defined in [`docs/api_contracts.md`](api_contracts.md).
5. **Frontend (`frontend/`):**
   - **Boundary:** Consumes only the documented `/api/*` HTTP endpoints and JSON contracts; never depends on chunk storage format, vector index internals, or LLM provider choice.

## Grounding & Comparability Rules

1. **Page Numbering Standard:** Citations and chunks use **one-based physical PDF page numbering** (`pdf_page >= 1`). Printed report page labels (`printed_page`) are preserved separately as metadata where available and never fabricated.
2. **Provisional Fiscal Year Verification:** `"2025-26"` is **provisional** until verified against all three downloaded PDF reports (`hcltech_fy26.pdf`, `techm_fy26.pdf`, `wipro_fy26.pdf`). Any differences in fiscal year, units, or reporting scope (e.g., consolidated vs. standalone) must be explicitly documented.
3. **Strict Refusal Policy:** Unsupported or out-of-scope questions must return `status: "not_found"` with `answer: "Not found in the reports."` and `citations: []`.

## Modularity & Technology Flexibility

- Initial preferences (PyMuPDF, pdfplumber, Sentence Transformers, FAISS, BM25, Gemini API, FastAPI, React + Vite + Tailwind + Recharts) are isolated behind the `Protocol` interfaces in `backend/app/schemas/interfaces.py`.
- PDF extractors, embedding models, vector stores, retrieval methods, LLM providers, and chart components can be swapped independently without changing API or data contracts.
- Provider names, model identifiers, and API keys are configured through `.env` (`.env.example`) without introducing unnecessary dependencies.
