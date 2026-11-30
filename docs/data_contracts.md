# Data Contracts (Placeholder)

> **Status:** Placeholder — finalize JSON/JSONL schemas with all team members before parallel implementation begins.

All data artifacts stored under `data/processed/`, `data/metrics/`, and `data/indexes/` must conform to the contracts defined here and mirrored in `backend/app/schemas/`.

## Global Rules

1. **Company Identifiers**:
   - `techm` — Tech Mahindra
   - `hcltech` — HCLTech
   - `wipro` — Wipro
2. **Page Numbering**:
   - `physical_page` (integer, **1-based**): Physical page index in the official PDF file. Required for every citation and chunk.
   - `printed_page_label` (string or `null`): Printed page label shown on the report page (preserved separately where available).
3. **Fiscal Year & Comparability**:
   - The **latest common fiscal year** across all three companies must be verified before report processing begins.
   - Every financial metric record must explicitly record `fiscal_year`, `unit`, `reporting_scope` (e.g., consolidated vs. standalone), and any comparability notes.

## Planned Schemas (To Be Finalized)

### 1. Document Metadata (`data/processed/documents.json` — TBD)
- `company_id`, `company_name`, `report_title`, `fiscal_year`, `pdf_filename`, `total_physical_pages`, `official_url`, `downloaded_at`

### 2. Page-aware Text Chunks (`data/processed/chunks.jsonl` — TBD)
- `chunk_id`, `company_id`, `report_title`, `fiscal_year`, `physical_page`, `printed_page_label`, `section`, `content_type` (`text` | `table`), `text`

### 3. Verified Financial Metrics (`data/metrics/*.json` — TBD)
- `company_id`, `metric_name`, `value`, `unit`, `fiscal_year`, `reporting_scope`, `report_title`, `physical_page`, `printed_page_label`, `verification_notes`

### 4. QA Citation & Answer Payload (`backend/app/schemas/` — TBD)
- `answer` (string; exact `"Not found in the reports."` on unsupported questions)
- `is_refusal` (boolean)
- `citations` (`company_id`, `report_title`, `physical_page`, `printed_page_label`, `excerpt`)
