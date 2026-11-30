# FinLens AI — Hackathon Report

> **DRAFT v1 (committed at the 4:00 pm checkpoint).** Written from the agreed design and repo state; update items 2, 6 and 8 with observed facts before the final commit.

## 1. Summary of Approach
FinLens AI compares Tech Mahindra, HCLTech and Wipro using only their annual reports. Two pipelines share fixed contracts: (R1) hand-verified metrics, each with its PDF page and excerpt, feed a comparison chart; (R2) page-aware chunks are retrieved and answered with citations built from chunk metadata, or the answer is "Not found in the reports."

## 2. Tools, Models and Key Libraries
Selected stack: FastAPI and Pydantic, PyMuPDF and pdfplumber, BM25 with optional Sentence Transformers/FAISS, Gemini API, React/Vite/Recharts, Pytest.

## 3. Constraints
Answers must come solely from the three reports; unsupported questions are refused. Citations use one-based physical PDF pages. A single working day limits scope to the two required features first.

## 4. Assumptions
Reports are machine-readable PDFs, not scans. All three cover the same fiscal year (2025-26 provisional until verified) on a consolidated basis. Any mismatch in year, unit or scope is stated on the chart.

## 5. Top Five Design Decisions
1. Contract-first modules (Pydantic schemas and Protocols) so five members build in parallel.
2. Physical one-based PDF pages are the citation standard; printed labels are kept separately.
3. Citations come from retrieved chunk metadata, never from LLM free text.
4. Missing metrics are null, never 0; every value carries page and excerpt.
5. Technical failures return HTTP errors; unsupported questions return a 200 "not_found" refusal.

## 6. AI Assistant Support
AI assistants (including Claude) scaffolded the repository, API layer and tests. Verification policy: Pytest contract tests, golden-question evaluation, and manual checking of every figure against its PDF page.

## 7. Prior Work Referred To
Open-source libraries listed in item 2 and their official documentation.

## 8. Failed Attempts
None recorded at draft time; see docs/failed_attempts.md.
