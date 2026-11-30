# API Contracts — FinLens AI

> **Status:** Finalized v1.0 for parallel development.  
> **Source of Truth (Code):** [`backend/app/schemas/`](../backend/app/schemas/__init__.py)

All frontend components must consume these HTTP endpoints rather than depending on backend file paths, vector store details, or LLM provider internals.

## Global Conventions

- **Base Prefix:** `/api`
- **Company IDs:** `"techm"` (Tech Mahindra), `"hcltech"` (HCLTech), `"wipro"` (Wipro)
- **Page References:** Every `pdf_page` is **1-based** physical PDF page numbering (`>= 1`). Deep links use `/api/reports/{company_id}#page={pdf_page}`.
- **Fiscal Year:** `"2025-26"` is provisional until verified against all three downloaded PDF reports.
- **Standard Error Payload (`ErrorResponse`):** All `4xx`/`5xx` technical or validation failures return structured JSON errors, never a `200 OK` with `status: "not_found"`:

```json
{
  "detail": "Human-readable error description",
  "error_code": "INTERNAL_ERROR"
}
```

---

## 1. `GET /api/health`

Health check endpoint confirming service availability.

- **Response Schema:** `HealthResponse` (`200 OK`)

```json
{
  "status": "ok",
  "service": "FinLens AI"
}
```

---

## 2. `GET /api/companies`

Returns the supported companies and provisional/verified report metadata for frontend filters and status badges.

- **Response Schema:** `CompaniesResponse` (`200 OK`)

```json
{
  "fiscal_year_verified": false,
  "provisional_fiscal_year": "2025-26",
  "companies": [
    {
      "company_id": "techm",
      "company": "Tech Mahindra",
      "report_title": null,
      "fiscal_year": "2025-26",
      "report_available": true,
      "pdf_url": "/api/reports/techm"
    },
    {
      "company_id": "hcltech",
      "company": "HCLTech",
      "report_title": null,
      "fiscal_year": "2025-26",
      "report_available": true,
      "pdf_url": "/api/reports/hcltech"
    },
    {
      "company_id": "wipro",
      "company": "Wipro",
      "report_title": null,
      "fiscal_year": "2025-26",
      "report_available": true,
      "pdf_url": "/api/reports/wipro"
    }
  ]
}
```

---

## 3. `GET /api/metrics`

Returns normalized financial metric records conforming to the Financial Metric Contract.

- **Query Parameters (Optional):**
  - `company_id`: `"techm"` | `"hcltech"` | `"wipro"`
  - `metric`: canonical metric key (e.g., `"revenue"`)
  - `fiscal_year`: fiscal year string (e.g., `"2025-26"`)
- **Response Schema:** `MetricsResponse` (`200 OK`)

```json
{
  "fiscal_year": "2025-26",
  "fiscal_year_verified": false,
  "count": 3,
  "metrics": [
    {
      "company_id": "techm",
      "company": "Tech Mahindra",
      "metric": "revenue",
      "value": null,
      "unit": "INR crore",
      "fiscal_year": "2025-26",
      "scope": "consolidated",
      "report_title": "Actual annual report title",
      "pdf_page": null,
      "source_excerpt": null,
      "notes": null
    },
    {
      "company_id": "hcltech",
      "company": "HCLTech",
      "metric": "revenue",
      "value": null,
      "unit": "INR crore",
      "fiscal_year": "2025-26",
      "scope": "consolidated",
      "report_title": "Actual annual report title",
      "pdf_page": null,
      "source_excerpt": null,
      "notes": null
    },
    {
      "company_id": "wipro",
      "company": "Wipro",
      "metric": "revenue",
      "value": null,
      "unit": "INR crore",
      "fiscal_year": "2025-26",
      "scope": "consolidated",
      "report_title": "Actual annual report title",
      "pdf_page": null,
      "source_excerpt": null,
      "notes": null
    }
  ]
}
```

- **Errors:**
  - `422 Unprocessable Entity` if an invalid `company_id` is supplied.
  - `503 Service Unavailable` if verified metrics data has not been generated yet.

---

## 4. `GET /api/comparison?metric=revenue`

Returns a frontend-ready (Recharts-compatible) comparison dataset across all three companies for the requested metric.

- **Query Parameters:**
  - `metric` (required): canonical metric key (e.g., `revenue`)
- **Response Schema:** `ComparisonResponse` (`200 OK`)

```json
{
  "metric": "revenue",
  "unit": "INR crore",
  "fiscal_year": "2025-26",
  "fiscal_year_verified": false,
  "comparable": true,
  "comparability_notes": null,
  "available_metrics": [
    "revenue"
  ],
  "data": [
    {
      "company_id": "techm",
      "company": "Tech Mahindra",
      "value": null,
      "unit": "INR crore",
      "fiscal_year": "2025-26",
      "scope": "consolidated",
      "report_title": "Actual annual report title",
      "pdf_page": null,
      "source_excerpt": null,
      "pdf_url": null,
      "notes": null
    },
    {
      "company_id": "hcltech",
      "company": "HCLTech",
      "value": null,
      "unit": "INR crore",
      "fiscal_year": "2025-26",
      "scope": "consolidated",
      "report_title": "Actual annual report title",
      "pdf_page": null,
      "source_excerpt": null,
      "pdf_url": null,
      "notes": null
    },
    {
      "company_id": "wipro",
      "company": "Wipro",
      "value": null,
      "unit": "INR crore",
      "fiscal_year": "2025-26",
      "scope": "consolidated",
      "report_title": "Actual annual report title",
      "pdf_page": null,
      "source_excerpt": null,
      "pdf_url": null,
      "notes": null
    }
  ]
}
```

- **Frontend Usage Notes:**
  - Bind Recharts `<BarChart data={response.data}>` to `XAxis dataKey="company"` and `Bar dataKey="value"`.
  - When a company's value is verified, `pdf_page` is a 1-based integer and `pdf_url` is `"/api/reports/{company_id}#page={pdf_page}"`.
  - Display `fiscal_year`, `unit`, `scope`, and `comparability_notes` alongside the chart.
- **Errors:**
  - `404 Not Found` (`ErrorResponse` with `error_code: "METRIC_NOT_FOUND"`) if `metric` is unknown.
  - `422 Unprocessable Entity` if `metric` query parameter is missing or empty.

---

## 5. `POST /api/ask`

Accepts a natural-language user question and returns a report-grounded answer with retrieved citations, or a strict refusal when unsupported by the annual reports.

- **Request Schema:** `AskRequest` (`application/json`)

```json
{
  "question": "Compare the AI strategies of all three companies."
}
```

- **Allowed `status` Values:**
  - `"answered"` — Sufficient retrieved evidence answers the question; `citations` contains `>= 1` entry.
  - `"partially_answered"` — Evidence was found for one or two companies, while others lack coverage (`missing_companies` lists uncovered `company_id` values); `citations` contains `>= 1` entry.
  - `"not_found"` — The reports do not contain evidence supporting the question; `answer` MUST be `"Not found in the reports."` and `citations` MUST be `[]`.

- **Response Schema (`200 OK` — `answered` example):**

```json
{
  "answer": "Grounded answer",
  "status": "answered",
  "citations": [
    {
      "citation_id": "S1",
      "company_id": "techm",
      "company": "Tech Mahindra",
      "report_title": "Actual annual report title",
      "fiscal_year": "2025-26",
      "pdf_page": 1,
      "section": null,
      "excerpt": "Supporting report evidence",
      "pdf_url": "/api/reports/techm#page=1"
    }
  ],
  "missing_companies": []
}
```

- **Response Schema (`200 OK` — `partially_answered` example):**

```json
{
  "answer": "Grounded partial answer covering only companies with retrieved evidence.",
  "status": "partially_answered",
  "citations": [
    {
      "citation_id": "S1",
      "company_id": "hcltech",
      "company": "HCLTech",
      "report_title": "Actual annual report title",
      "fiscal_year": "2025-26",
      "pdf_page": 1,
      "section": null,
      "excerpt": "Supporting report evidence",
      "pdf_url": "/api/reports/hcltech#page=1"
    }
  ],
  "missing_companies": [
    "techm",
    "wipro"
  ]
}
```

- **Response Schema (`200 OK` — `not_found` example):**

```json
{
  "answer": "Not found in the reports.",
  "status": "not_found",
  "citations": [],
  "missing_companies": [
    "techm",
    "hcltech",
    "wipro"
  ]
}
```

- **Grounding & Error Rules:**
  - Citations MUST be constructed from retrieved `DocumentChunk` metadata and verified excerpts—never invented by the LLM.
  - Technical failures MUST return proper HTTP error codes (`ErrorResponse`), never `200 OK` with `status: "not_found"`:
    - `422 Unprocessable Entity` (`INVALID_QUESTION`) for empty/blank `question`
    - `503 Service Unavailable` (`RAG_NOT_READY` / `LLM_UNCONFIGURED`) if chunks/indexes are missing or provider credentials are unset
    - `502 Bad Gateway` (`LLM_PROVIDER_ERROR`) if the upstream LLM provider fails or times out
    - `500 Internal Server Error` (`INTERNAL_ERROR`) on unexpected backend exceptions

---

## 6. `GET /api/sources`

Returns the official annual report source register for all three companies.

- **Response Schema:** `SourcesResponse` (`200 OK`)

```json
{
  "fiscal_year_verified": false,
  "sources": [
    {
      "company_id": "techm",
      "company": "Tech Mahindra",
      "report_title": null,
      "fiscal_year": "2025-26",
      "official_url": null,
      "download_date": null,
      "pdf_filename": "techm_fy26.pdf",
      "total_pdf_pages": null,
      "pdf_available": true,
      "pdf_url": "/api/reports/techm"
    },
    {
      "company_id": "hcltech",
      "company": "HCLTech",
      "report_title": null,
      "fiscal_year": "2025-26",
      "official_url": null,
      "download_date": null,
      "pdf_filename": "hcltech_fy26.pdf",
      "total_pdf_pages": null,
      "pdf_available": true,
      "pdf_url": "/api/reports/hcltech"
    },
    {
      "company_id": "wipro",
      "company": "Wipro",
      "report_title": null,
      "fiscal_year": "2025-26",
      "official_url": null,
      "download_date": null,
      "pdf_filename": "wipro_fy26.pdf",
      "total_pdf_pages": null,
      "pdf_available": true,
      "pdf_url": "/api/reports/wipro"
    }
  ]
}
```

---

## 7. `GET /api/reports/{company_id}`

Streams or serves the official annual report PDF file for inline viewing and `#page={pdf_page}` navigation.

- **Path Parameter:**
  - `company_id`: `"techm"` | `"hcltech"` | `"wipro"`
- **Success Response (`200 OK`):**
  - `Content-Type: application/pdf`
  - `Content-Disposition: inline; filename="<pdf_filename>"`
  - Binary PDF stream supporting browser `#page=<1-based physical page>` fragments.
- **Errors:**
  - `422 Unprocessable Entity` if `company_id` is not `"techm"`, `"hcltech"`, or `"wipro"`.
  - `404 Not Found` (`ErrorResponse` with `error_code: "REPORT_NOT_FOUND"`) if the PDF file does not exist under `data/reports/`.
