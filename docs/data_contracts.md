# Data Contracts — FinLens AI

> **Status:** Finalized v1.0 for parallel development.  
> **Source of Truth (Code):** [`backend/app/schemas/`](../backend/app/schemas/__init__.py)

All artifacts stored under `data/processed/`, `data/metrics/`, and `data/indexes/` must conform strictly to these contracts.

## Global Rules

1. **Company Identifiers & Names:**
   - `techm` → `"Tech Mahindra"`
   - `hcltech` → `"HCLTech"`
   - `wipro` → `"Wipro"`
2. **Provisional Fiscal Year:**
   - `"2025-26"` is **provisional** until verified against all three downloaded PDF reports (`techm_fy26.pdf`, `hcltech_fy26.pdf`, `wipro_fy26.pdf`).
   - All three companies must be aligned to the **latest common fiscal year**, or any differences in fiscal year, currency/unit, or reporting scope must be explicitly documented in `notes` and `comparability_notes`.
3. **One-Based Physical PDF Page Numbering:**
   - `pdf_page` is a **1-based** physical page index in the PDF (`pdf_page >= 1`).
   - `printed_page` preserves the printed footer/header label separately as a string (or `null` if unavailable).
   - **Never invent** `printed_page` labels or `section` titles; use `null` when unavailable.
4. **No Fabricated Values:**
   - Missing financial values MUST be `null`, **never `0`**.
   - `report_title` must reflect the actual title on the official annual report once verified.

---

## 1. Document Chunk Contract (JSONL)

- **Location:** `data/processed/chunks.jsonl` (or per-company JSONL files following the same schema)
- **Format:** UTF-8 JSON Lines (one JSON object per line)
- **Pydantic Model:** `DocumentChunk` in `backend/app/schemas/document.py`

### Field Specification

| Field | Type | Required | Constraints / Notes |
| --- | --- | --- | --- |
| `chunk_id` | `string` | Yes | Unique, deterministic identifier (e.g., `techm_p001_c01`) |
| `company_id` | `string` | Yes | `"techm"` \| `"hcltech"` \| `"wipro"` |
| `company` | `string` | Yes | `"Tech Mahindra"` \| `"HCLTech"` \| `"Wipro"` |
| `report_title` | `string` | Yes | Actual annual report title from the verified PDF |
| `fiscal_year` | `string` | Yes | Verified common fiscal year (provisional: `"2025-26"`) |
| `pdf_page` | `integer` | Yes | 1-based physical PDF page number (`>= 1`) |
| `printed_page` | `string \| null` | Yes | Printed report page label if reliably extracted, else `null` |
| `section` | `string \| null` | Yes | Section heading if reliably extracted, else `null` |
| `text` | `string` | Yes | Cleaned extracted report content (non-empty) |

### JSONL Record Example

```json
{
    "chunk_id": "unique_chunk_id",
    "company_id": "techm",
    "company": "Tech Mahindra",
    "report_title": "Actual annual report title",
    "fiscal_year": "2025-26",
    "pdf_page": 1,
    "printed_page": null,
    "section": null,
    "text": "Extracted report content"
}
```

---

## 2. Financial Metric Contract (JSON)

- **Location:** `data/metrics/metrics.json` (array of `FinancialMetric` objects, or structured payload wrapping verified records)
- **Format:** UTF-8 JSON
- **Pydantic Model:** `FinancialMetric` in `backend/app/schemas/metrics.py`

### Field Specification

| Field | Type | Required | Constraints / Notes |
| --- | --- | --- | --- |
| `company_id` | `string` | Yes | `"techm"` \| `"hcltech"` \| `"wipro"` |
| `company` | `string` | Yes | `"Tech Mahindra"` \| `"HCLTech"` \| `"Wipro"` |
| `metric` | `string` | Yes | Canonical snake_case metric key (e.g., `"revenue"`, `"net_profit"`, `"operating_margin"`) |
| `value` | `number \| null` | Yes | Numeric value; **must be `null` (not `0`) if missing** |
| `unit` | `string` | Yes | Normalized unit (e.g., `"INR crore"`, `"%"`, `"USD million"`) |
| `fiscal_year` | `string` | Yes | Verified common fiscal year (provisional: `"2025-26"`) |
| `scope` | `string` | Yes | Reporting scope (e.g., `"consolidated"` or `"standalone"`) |
| `report_title` | `string` | Yes | Actual annual report title |
| `pdf_page` | `integer \| null` | Yes | 1-based physical PDF page number (`>= 1`) where the value appears, or `null` if unavailable |
| `source_excerpt` | `string \| null` | Yes | Verbatim line/table snippet from the report supporting the value, or `null` |
| `notes` | `string \| null` | Yes | Definition, unit conversion, scope difference, or missing-value explanation |

### JSON Record Example

```json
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
}
```

### Comparability & Verification Rules

- Verify metric definitions (e.g., Revenue from Operations vs. Total Income, PAT vs. Profit attributable to owners) across all three companies before finalizing normalized values.
- Keep `scope` consistent across peers (prefer `"consolidated"`). If any company differs in `scope`, `unit`, or `fiscal_year`, record the difference explicitly in `notes` and surface `comparable: false` with `comparability_notes` in `GET /api/comparison`.

---

## 3. Source Register Contract (JSON)

- **Location:** `data/metrics/sources.json` or `data/processed/sources.json`
- **Pydantic Model:** `SourceRecord` in `backend/app/schemas/document.py`

### JSON Record Example

```json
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
}
```
