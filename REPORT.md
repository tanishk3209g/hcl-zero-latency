# FinLens AI — Hackathon Report

## 1. Summary of Approach
FinLens AI compares Tech Mahindra, HCLTech and Wipro solely from their FY 2025-26 annual reports. Two pipelines share fixed contracts: (R1) verified metrics with PDF pages and excerpts feed comparison charts; (R2) page-aware chunks drive grounded answers with metadata citations or "Not found in the reports."

## 2. Tools, Models and Key Libraries
FastAPI, Pydantic, PyMuPDF, pdfplumber, rank-bm25, Sentence Transformers (`all-MiniLM-L6-v2`), local Qdrant with RRF, Google Gemini (`google-genai`) with extractive fallback, React, Vite, Tailwind, Recharts, Pytest.

## 3. Constraints
Answers come solely from the three reports; unsupported queries are refused. Citations use one-based physical PDF pages. Single-day scope prioritized retrieval quality, citation accuracy, and honest refusals over UI polish.

## 4. Assumptions
All three PDFs are machine-readable FY 2025-26 integrated annual reports (683, 462, 548 pages). Wipro consolidated statements follow IFRS while Tech Mahindra and HCLTech follow Ind AS; differences are shown in comparability notes.

## 5. Top Five Design Decisions
1. Contract-first Pydantic schemas and Protocols for parallel five-member development.
2. One-based physical PDF pages for citations; printed labels stored separately.
3. Citations built from retrieved chunk metadata, never LLM free text.
4. Missing metrics stay null, never 0; values carry page and excerpt.
5. Technical failures return HTTP errors; unsupported queries return 200 "not_found".

## 6. AI Assistant Support
AI coding assistants helped scaffold the repo, FastAPI backend, ingestion, retrieval, UI, and tests. Verified via 70+ Pytest tests, live API probes, golden-question evaluation, and manual PDF checks.

## 7. Prior Work Referred To
Open-source libraries in item 2 and their official documentation.

## 8. Failed Attempts
Analytics factory wiring, five missing metric `pdf_page` values, Qdrant Windows SQLite locks, `FY2030`/news refusal gaps, and frontend/backend schema mismatches (`source`/`found`/`snippet` vs flat contract) were caught and fixed (`docs/failed_attempts.md`).
