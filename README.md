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

Initial preferred stack (kept modular behind stable module interfaces and environment configuration):
- **Frontend:** React + Vite, Tailwind CSS, Recharts
- **Backend & Testing:** FastAPI, Python, Uvicorn, Pytest
- **Document Processing & Data:** PyMuPDF, pdfplumber, JSON and JSONL
- **Retrieval & AI:** Sentence Transformers, FAISS, BM25, Gemini API (configurable via `.env`)

## Installation and Run Instructions

> **Current Status:** Full stack integrated on `feature/backend-integration` — Member 2 ingestion (`data/processed/chunks.jsonl`, 1,691 indexed pages), Member 3 verified analytics (`data/metrics/metrics.json`, 49 metric records), Member 1 hybrid RAG engine (`backend/app/retrieval/`, `backend/app/generation/`), and Member 4 React + Vite UI (`frontend/`).

### 1. Configure Environment Variables

```bash
cp .env.example .env
```

### 2. Run the Backend API Service

```bash
cd backend
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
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
# Contract, ingestion, and analytics tests (from backend/)
pytest -q

# Golden-question evaluation against a running API (from repo root)
python evaluation/run_eval.py --url http://127.0.0.1:8000
```

## Source Register

| Company | `company_id` | Report Title | Fiscal Year | Official Download URL | Download Date |
| --- | --- | --- | --- | --- | --- |
| Tech Mahindra | `techm` | Integrated Annual Report 2025-26 | 2025-26 | _TBD (collect from downloader)_ | 2026-11-30 |
| HCLTech | `hcltech` | HCLTech Integrated Annual Report 2025-26 | 2025-26 | _TBD (collect from downloader)_ | 2026-11-30 |
| Wipro | `wipro` | Wipro Integrated Annual Report 2025-26 | 2025-26 | _TBD (collect from downloader)_ | 2026-11-30 |

## Team Contributions

> Final submission requirement: three sentences summarizing contributions for each of the five team members. Module ownership is defined in [docs/team_ownership.md](docs/team_ownership.md).

- **Member 1 (AI/RAG Engineer):** _TBD — three sentences describing retrieval, embeddings, LLM generation, citation validation, and refusal implementation._
- **Member 2 (Document Processing Engineer):** _TBD — three sentences describing PDF extraction, cleaning, page-aware chunking, table extraction, and document metadata._
- **Member 3 (Financial Analytics Engineer):** _TBD — three sentences describing financial metric extraction, normalization, verification, and deterministic calculations._
- **Member 4 (Frontend Engineer):** _TBD — three sentences describing the dashboard, comparison charts, question box, answer display, and evidence viewer._
- **Member 5 (Backend and QA Engineer):** Designed and implemented the contract-first FastAPI backend, Pydantic data/API schemas, error semantics (`422`/`502`/`503`), and citation-verification guardrails in `backend/app/`. Coordinated cross-branch integration across ingestion, financial analytics, and retrieval modules, resolving schema, alias, and missing-citation gaps via automated contract and real-data gate tests (`pytest`). Authored the preflight PDF verifier, `REPORT.md` word-count validator, `evaluation/run_eval.py` golden-question harness, and integration documentation.

## Failed Attempts

Genuine technical dead ends and troubleshooting notes are tracked in [docs/failed_attempts.md](docs/failed_attempts.md).

## AI Assistant Usage and Verification

- **Usage:** AI coding assistance was used to scaffold the initial repository structure, configuration templates, and documentation placeholders.
- **Verification:** All generated directory layouts, configuration files, and endpoint definitions must be inspected and verified directly against repository requirements before building downstream modules.
