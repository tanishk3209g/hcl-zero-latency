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
| Tech Mahindra | `techm` | Pending report verification |
| HCLTech | `hcltech` | Pending report verification |
| Wipro | `wipro` | Pending report verification |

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

> **Current Status:** Repository skeleton initialized with minimal FastAPI health endpoint (`GET /api/health`).

### 1. Configure Environment Variables

```bash
cp .env.example .env
```

### 2. Run the Backend Health Service

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Verify the health endpoint:

```bash
curl http://127.0.0.1:8000/api/health
```

Expected response:

```json
{"status":"ok","service":"FinLens AI"}
```

## Source Register

> Populate this table once the latest common fiscal year across Tech Mahindra, HCLTech, and Wipro is verified and the official PDFs are downloaded into `data/reports/`.

| Company | `company_id` | Report Title | Fiscal Year | Official Download URL | Download Date |
| --- | --- | --- | --- | --- | --- |
| Tech Mahindra | `techm` | _TBD (verify latest common FY)_ | _TBD_ | _TBD_ | _TBD_ |
| HCLTech | `hcltech` | _TBD (verify latest common FY)_ | _TBD_ | _TBD_ | _TBD_ |
| Wipro | `wipro` | _TBD (verify latest common FY)_ | _TBD_ | _TBD_ | _TBD_ |

## Team Contributions

> Final submission requirement: three sentences summarizing contributions for each of the five team members. Module ownership is defined in [docs/team_ownership.md](docs/team_ownership.md).

- **Member 1 (AI/RAG Engineer):** _TBD — three sentences describing retrieval, embeddings, LLM generation, citation validation, and refusal implementation._
- **Member 2 (Document Processing Engineer):** _TBD — three sentences describing PDF extraction, cleaning, page-aware chunking, table extraction, and document metadata._
- **Member 3 (Financial Analytics Engineer):** _TBD — three sentences describing financial metric extraction, normalization, verification, and deterministic calculations._
- **Member 4 (Frontend Engineer):** _TBD — three sentences describing the dashboard, comparison charts, question box, answer display, and evidence viewer._
- **Member 5 (Backend and QA Engineer):** _TBD — three sentences describing FastAPI endpoints, API/data contracts, integration, Pytest validation, and documentation coordination._

## Failed Attempts

Genuine technical dead ends and troubleshooting notes are tracked in [docs/failed_attempts.md](docs/failed_attempts.md). _(No entries recorded yet.)_

## AI Assistant Usage and Verification

- **Usage:** AI coding assistance was used to scaffold the initial repository structure, configuration templates, and documentation placeholders.
- **Verification:** All generated directory layouts, configuration files, and endpoint definitions must be inspected and verified directly against repository requirements before building downstream modules.
