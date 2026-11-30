# FinLens AI — Annual Report Intelligence Platform

> **Hackathon:** HCLTech AI Engineer Hackathon at NIT Kurukshetra  
> **Repository:** <https://github.com/tanishk3209g/hcl-zero-latency>

## Project Overview

**FinLens AI** is an evidence-grounded financial analytics and AI question-answering platform built over the official annual reports of three major Indian IT services companies. Every comparative metric and natural-language answer is strictly grounded in official PDF disclosures with page-level traceability.

## Problem Statement

Financial analysts and stakeholders reviewing multi-hundred-page corporate annual reports face two core challenges:
1. Comparing key financial metrics across peers with consistent fiscal years, units, and reporting scopes without manual transcription errors.
2. Answering arbitrary natural-language questions over dense filings without hallucination, unsupported extrapolation, or missing page-level citations.

FinLens AI addresses both by separating deterministic verified financial comparison charts (R1) from retrieval-augmented, citation-validated question answering with strict refusal on unsupported queries (R2).

## Selected Companies

| Company Name | `company_id` | Status |
| --- | --- | --- |
| Tech Mahindra | `techm` | Verified FY 2025-26 (683 pages, `data/reports/techm_fy26.pdf`) |
| HCLTech | `hcltech` | Verified FY 2025-26 (462 pages, `data/reports/hcltech_fy26.pdf`) |
| Wipro | `wipro` | Verified FY 2025-26 (548 pages, `data/reports/wipro_fy26.pdf`) |

> **Pre-Processing Requirement:** The **latest common fiscal year** across all three companies must be verified before downloading and processing the annual reports. Any differences in fiscal years, units, or reporting scope (e.g., consolidated vs. standalone) must be explicitly stated.
>
> **Citation Standard:** All citations use **one-based physical PDF page numbering** (`physical_page >= 1`). Printed report page labels are preserved separately where available.

## Architecture

FinLens AI follows two modular pipelines sharing stable data and API contracts (see [docs/architecture.md](docs/architecture.md)):

1. **Question-Answering Pipeline:** `Annual Report PDFs -> Document Processing -> Page-aware Text Chunks -> Retrieval -> Grounded Answer Generation -> Citation Validation -> FastAPI -> Frontend Question Box`
2. **Financial Comparison Pipeline:** `Annual Report PDFs -> Verified Financial Metrics -> Structured JSON -> FastAPI -> Comparison Charts`

Supporting architecture and contract documents:
- [docs/architecture.md](docs/architecture.md)
- [docs/api_contracts.md](docs/api_contracts.md)
- [docs/data_contracts.md](docs/data_contracts.md)
- [docs/team_ownership.md](docs/team_ownership.md)
- [docs/failed_attempts.md](docs/failed_attempts.md)

## Technology Stack

Modular stack isolated behind `typing.Protocol` interfaces and environment configuration:
- **Frontend:** React + Vite, Tailwind CSS, Recharts
- **Backend & Testing:** FastAPI, Python, Uvicorn, Pytest
- **Document Processing & Data:** PyMuPDF, `pdfminer.six`, pdfplumber, JSON and JSONL
- **Retrieval & AI:** `rank-bm25`, Sentence Transformers (`all-MiniLM-L6-v2`), Qdrant + RRF, Google Gemini (`google-genai`, configurable via `.env`) with extractive fallback

## Installation and Run Instructions

> **Current Status:** Full stack integrated on `main` — Member 2 ingestion (`data/processed/chunks.jsonl`, 1,691 indexed pages), Member 3 verified analytics (`data/metrics/metrics.json`, 49 metric records), Member 1 hybrid RAG engine (`backend/app/retrieval/`, `backend/app/generation/`), and Member 4 React + Vite UI (`frontend/`).

### 1. Configure Environment Variables

```bash
cp .env.example .env
```

Edit `.env` at the repository root and set `GEMINI_API_KEY`, `GEMINI_MODEL` (e.g. `gemini-3.5-flash-lite`), and `MOCK_MODE=0` (use `ENABLE_SEMANTIC=0` for instant BM25 + Gemini startup without building the local Qdrant index on CPU).

### 2. Run the Backend API Service

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
pip install -r requirements-ml.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Verify service health and module integration status:

```bash
curl http://127.0.0.1:8000/api/health
curl http://127.0.0.1:8000/api/status
curl "http://127.0.0.1:8000/api/comparison?metric=revenue"
```

Expected `/api/health` response:

```json
{"status":"ok","service":"FinLens AI"}
```

### 3. Run the Frontend UI (React + Vite)

```bash
cd frontend
npm install
npm run dev
```

Open `http://127.0.0.1:5173` (Vite proxies `/api` to `http://localhost:8000`).

### 4. Run Tests and Golden Evaluation

```bash
# Contract, ingestion, retrieval, generation, and analytics tests (from repo root)
python -m pytest backend/tests/test_api_contract.py backend/tests/test_ingestion.py backend/tests/test_analytics_fy26.py backend/tests/test_retrieval.py backend/tests/test_generation.py -q

# Golden-question evaluation against a running API (from repo root)
python evaluation/run_eval.py --url http://127.0.0.1:8000

# Verify REPORT.md word limit (<= 300 words) and required sections
python scripts/check_report.py
```

## Source Register

| Company | `company_id` | Report Title | Fiscal Year | Official Download URL | Download Date |
| --- | --- | --- | --- | --- | --- |
| Tech Mahindra | `techm` | Integrated Annual Report 2025-26 | 2025-26 | <https://www.techmahindra.com/en-in/investors/> | 2026-11-30 |
| HCLTech | `hcltech` | HCLTech Integrated Annual Report 2025-26 | 2025-26 | <https://www.hcltech.com/investors/annual-report> | 2026-11-30 |
| Wipro | `wipro` | Wipro Integrated Annual Report 2025-26 | 2025-26 | <https://www.wipro.com/en/investor/annual-reports/> | 2026-11-30 |

## Team Contributions

> Final submission requirement: three sentences summarizing contributions for each of the five team members. Module ownership is defined in [docs/team_ownership.md](docs/team_ownership.md).

- **Member 1 (AI/RAG Engineer — Tanishk Patodi):** Built the hybrid retrieval pipeline in `backend/app/retrieval/` combining BM25 lexical search, MiniLM (`all-MiniLM-L6-v2`) dense embeddings, persistent Qdrant indexing, company-aware query routing, and reciprocal rank fusion. Implemented the grounded generation engine in `backend/app/generation/` featuring Google Gemini (`google-genai`) structured output, evidence sufficiency checking with bounded expansion, programmatic citation validation, conservative extractive fallback, and strict `"Not found in the reports."` refusal handling. Delivered comprehensive unit and full-corpus end-to-end tests in `test_retrieval.py`, `test_retrieval_full.py`, `test_generation.py`, and `test_rag_e2e.py`.
- **Member 2 (Document Processing Engineer — Amit Kumar):** Implemented the page-aware PDF ingestion pipeline in `backend/app/ingestion/` using PyMuPDF and `pdfminer.six` fallback with header/footer chrome removal and Unicode/soft-hyphen normalization. Generated the validated 5,047-chunk corpus (`data/processed/chunks.jsonl`), 149-chunk smoke subset (`sample_chunks.jsonl`), and verified source metadata (`sources.json`) preserving 1-based physical PDF page numbers across all three FY 2025-26 reports. Added ingestion unit and schema validation tests in `backend/tests/test_ingestion.py`.
- **Member 3 (Financial Analytics Engineer — Ashish Kumar Ojha):** Extracted and manually verified 49 FY 2025-26 financial metric records across 17 canonical metrics for Tech Mahindra, HCLTech, and Wipro in `data/metrics/metrics.json`, with every non-null figure linked to its 1-based `pdf_page` and verbatim `source_excerpt`. Normalized INR million disclosures into INR crore, explicitly preserved missing metrics as `null`, and documented Ind AS vs. IFRS and segment comparability caveats in `backend/app/analytics/financial.py`. Implemented deterministic analytics helpers (`highest`, `lowest`, `absolute_difference`, `percentage_difference`, `revenue_per_employee`, `profit_margin`) alongside Pytest and stdlib verification suites (`test_analytics_fy26.py`, `validate_analytics_stdlib.py`).
- **Member 4 (Frontend Engineer — Gaurav):** Built the React, Vite, and Tailwind CSS dashboard under `frontend/` featuring an interactive Recharts peer comparison chart (`MetricChart`), source-backed comparison table (`MetricTable`), and segment visualization (`SegmentChart`). Implemented the natural-language `QuestionBox`, grounded `AnswerCard` with coverage status badges, and `EvidenceModal` displaying cited report titles, excerpts, and deep links to PDF pages. Created both a `MOCK_MODE` UI fallback (`mockData.js`) for independent development and Vite API proxy wiring (`/api`) for live backend integration.
- **Member 5 (Backend and QA Engineer — Rishit Chandra):** Designed and implemented the contract-first FastAPI backend, Pydantic data/API schemas, error semantics (`422`/`502`/`503`), and citation-verification guardrails in `backend/app/`. Coordinated cross-branch integration across ingestion, financial analytics, retrieval/generation, and frontend modules, resolving schema, alias, refusal, and missing-citation gaps via automated contract and real-data gate tests (`pytest`). Authored the preflight PDF verifier, `REPORT.md` word-count validator, `evaluation/run_eval.py` golden-question harness, and integration documentation.

## Failed Attempts

Genuine technical dead ends and troubleshooting notes are tracked in [docs/failed_attempts.md](docs/failed_attempts.md).

## AI Assistant Usage and Verification

- **Usage:** AI coding assistants helped scaffold the repository structure, FastAPI integration layer, PDF ingestion, hybrid RAG retrieval/generation, React UI components, and test suites.
- **Verification:** All generated modules were verified directly via Pytest unit, contract, and real-data gate suites, live HTTP endpoint probes, golden-question evaluation (`evaluation/run_eval.py`), and manual cross-checks of financial metrics and citations against physical PDF pages.
