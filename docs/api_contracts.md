# API Contracts (Placeholder)

> **Status:** Placeholder — finalize request/response schemas with all team members before parallel implementation begins.

All endpoint schemas must stay aligned with `backend/app/schemas/` and `docs/data_contracts.md`.

## Implemented Endpoints

### `GET /api/health`

Health check endpoint verifying that the FastAPI service is running.

**Response (`200 OK`):**

```json
{
  "status": "ok",
  "service": "FinLens AI"
}
```

## Planned Endpoints (To Be Finalized)

### 1. `GET /api/companies`
- Purpose: Return metadata and source register entries for the supported companies (`techm`, `hcltech`, `wipro`), including verified latest common fiscal year.
- Schema: TBD.

### 2. `GET /api/metrics/compare`
- Purpose: Return verified, comparable financial metrics across all three companies for R1 comparison charts, including units, reporting scope, fiscal year, and one-based physical PDF page citations (plus printed page labels where available).
- Schema: TBD.

### 3. `POST /api/qa`
- Purpose: Accept a natural-language user question and optional filters, returning a report-grounded answer with company, report title, and page-level citations, or exact refusal `"Not found in the reports."`.
- Schema: TBD.

### 4. `GET /api/evidence` (Optional / TBD)
- Purpose: Retrieve supporting snippet/table evidence for a given citation (`company_id`, `physical_page`) for the frontend evidence viewer.
- Schema: TBD.
