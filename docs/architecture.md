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
    -> Document Processing
    -> Page-aware Text Chunks
    -> Retrieval
    -> Grounded Answer Generation
    -> Citation Validation
    -> FastAPI
    -> Frontend Question Box
```

- **Document Processing (`backend/app/ingestion/`)**: Extracts text, tables, and document metadata while preserving exact page boundaries.
- **Page-aware Text Chunks (`data/processed/`)**: Stores structured chunks tagged with `company_id`, report title, fiscal year, and page references.
- **Retrieval (`backend/app/retrieval/`)**: Combines semantic and lexical retrieval over indexed chunks (`data/indexes/`).
- **Grounded Answer Generation (`backend/app/generation/`)**: Generates answers strictly from retrieved report evidence and enforces refusal (`"Not found in the reports."`) when evidence is insufficient.
- **Citation Validation (`backend/app/generation/`)**: Verifies that every factual claim carries a valid `company_id`, report title, and physical PDF page citation.

### 2. Verified Financial Analytics & Comparison

```text
Annual Report PDFs
    -> Verified Financial Metrics
    -> Structured JSON
    -> FastAPI
    -> Comparison Charts
```

- **Verified Financial Metrics (`backend/app/analytics/`)**: Extracts, normalizes, and deterministically verifies comparable financial metrics across all three companies.
- **Structured JSON (`data/metrics/`)**: Persists verified metrics with explicit fiscal years, units, reporting scopes, and source page references.
- **Comparison Charts (`frontend/`)**: Renders interactive cross-company charts backed exclusively by verified metric JSON served through FastAPI.

## Grounding & Comparability Rules

1. **Page Numbering Standard**: Citations use **one-based physical PDF page numbering** (`physical_page >= 1`). Printed report page labels (e.g., Roman numerals or offset page numbers printed in footers/headers) must be preserved separately as metadata where available.
2. **Fiscal Year Verification**: Before processing any annual reports, the team must verify the **latest common fiscal year** available across Tech Mahindra, HCLTech, and Wipro. Any differences in fiscal year, currency/units, or reporting scope (e.g., consolidated vs. standalone) must be explicitly documented and surfaced.
3. **Strict Refusal Policy**: Unsupported or out-of-scope questions must return `"Not found in the reports."` rather than relying on model prior knowledge.

## Modularity & Technology Flexibility

While initial stack preferences include PyMuPDF/pdfplumber, Sentence Transformers, FAISS/BM25, Gemini API, FastAPI, and React + Vite + Tailwind + Recharts, module boundaries are designed around stable input/output contracts (`backend/app/schemas/` and `docs/*_contracts.md`):

- PDF extractors, embedding models, vector stores, retrieval strategies, LLM providers, and chart libraries can be swapped independently without modifying unrelated modules.
- Model names, provider settings, and API keys are externalized via environment configuration (`.env`).
