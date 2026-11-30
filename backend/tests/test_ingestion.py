"""Unit and contract-validation tests for the FinLens AI ingestion pipeline."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ingestion import (  # noqa: E402
    PyPDFiumExtractor,
    ReportIngestor,
    build_source_record,
    load_chunks_jsonl,
    split_page_text,
)
from app.ingestion.extractor import (  # noqa: E402
    _extract_metadata_and_strip_chrome,
    _needs_pdfminer_fallback,
    _normalize_chars,
)
from app.ingestion.pipeline import select_sample_chunks  # noqa: E402
from app.schemas import DocumentChunk, SourceRecord, SourcesResponse  # noqa: E402


class _FakeExtractor:
    """In-memory PDFExtractor stub for deterministic unit testing."""

    def __init__(self, pages: list[dict[str, object]]) -> None:
        self._pages = pages

    def extract_pages(self, pdf_path: Path) -> list[dict[str, object]]:
        return self._pages


class TestIngestionUnit(unittest.TestCase):
    """Unit tests for text cleaning, metadata extraction, and page-aware chunking."""

    def test_normalize_chars_fixes_soft_hyphen_and_strips_pua_and_ctrl(self) -> None:
        raw = "macro\x02economic\xa0growth\uf09f\r\nline\x00two\x83bullet"
        cleaned = _normalize_chars(raw)
        self.assertEqual(cleaned, "macro-economic growth\nlinetwo•bullet")

    def test_needs_pdfminer_fallback_ignores_soft_hyphen_and_bullets(self) -> None:
        self.assertFalse(_needs_pdfminer_fallback("non\x02financial\n•item\x83"))
        self.assertTrue(_needs_pdfminer_fallback("Annual Repo\x15"))
        self.assertTrue(_needs_pdfminer_fallback("pe\x8cormance"))

    def test_extract_metadata_strips_chrome_without_fabricating(self) -> None:
        lines = [
            "About the Report",
            "This report covers FY26.",
            "02",
            "Integrated Annual Report 2025-26",
        ]
        printed_page, section, body = _extract_metadata_and_strip_chrome(
            lines, company_hint="techm_fy26"
        )
        self.assertEqual(printed_page, "02")
        self.assertEqual(section, "About the Report")
        self.assertEqual(body, ["About the Report", "This report covers FY26."])

        # Missing printed page / section must remain None
        p_none, s_none, b_none = _extract_metadata_and_strip_chrome(
            ["Some ordinary body paragraph without headers."],
            company_hint="techm_fy26",
        )
        self.assertIsNone(p_none)
        self.assertIsNone(s_none)
        self.assertEqual(b_none, ["Some ordinary body paragraph without headers."])

    def test_wipro_spread_header_and_acronym_casing(self) -> None:
        lines = [
            "32 CORPORATE OVERVIEW 33 WIPRO INTEGRATED ANNUAL REPORT 2025-26",
            "Awards and Recognitions",
        ]
        printed_page, section, body = _extract_metadata_and_strip_chrome(
            lines, company_hint="wipro_fy26"
        )
        self.assertEqual(printed_page, "32-33")
        self.assertEqual(section, "Corporate Overview")
        self.assertEqual(body, ["Awards and Recognitions"])

        lines_ind_as = [
            "310WIPRO INTEGRATED ANNUAL REPORT 2025-26",
            "STATUTORY REPORTS AND FINANCIAL STATEMENTS CONSOLIDATED FINANCIAL STATEMENT UNDER IND AS",
            "Revenue from operations 926,240",
        ]
        p2, s2, b2 = _extract_metadata_and_strip_chrome(
            lines_ind_as, company_hint="wipro_fy26"
        )
        self.assertEqual(p2, "310")
        self.assertEqual(s2, "Consolidated Financial Statement Under Ind AS")
        self.assertEqual(b2, ["Revenue from operations 926,240"])

    def test_split_page_text_bounds_and_overlap(self) -> None:
        lines = [f"Row {i}: value {i * 100} and supporting commentary text." for i in range(40)]
        text = "\n".join(lines)
        chunks = split_page_text(text, target_chars=300, max_chars=400, overlap_chars=60)
        self.assertGreater(len(chunks), 2)
        for chunk in chunks:
            self.assertTrue(chunk.strip())
            self.assertLessEqual(len(chunk), 400)

    def test_ingestor_round_trip_and_skips_empty_pages(self) -> None:
        fake_pages = [
            {"pdf_page": 1, "printed_page": None, "section": None, "text": ""},
            {
                "pdf_page": 2,
                "printed_page": "01",
                "section": "About the Report",
                "text": "First paragraph on page two.\nSecond line on page two.",
            },
        ]
        source = SourceRecord(
            company_id="techm",
            company="Tech Mahindra",
            report_title="Integrated Annual Report 2025-26",
            fiscal_year="2025-26",
            pdf_filename="techm_fy26.pdf",
            total_pdf_pages=2,
            pdf_available=True,
            pdf_url="/api/reports/techm",
        )
        ingestor = ReportIngestor(extractor=_FakeExtractor(fake_pages))
        chunks = ingestor.ingest_report(Path("unused.pdf"), source)
        self.assertEqual(len(chunks), 1)
        self.assertEqual(chunks[0].chunk_id, "techm_p002_c01")
        self.assertEqual(chunks[0].pdf_page, 2)
        self.assertEqual(chunks[0].printed_page, "01")
        self.assertEqual(chunks[0].section, "About the Report")

        with tempfile.TemporaryDirectory() as tmpdir:
            out_path = Path(tmpdir) / "chunks.jsonl"
            ingestor.write_chunks_jsonl(chunks, out_path)
            loaded = load_chunks_jsonl(out_path)
            self.assertEqual(loaded, chunks)

    def test_select_sample_chunks_covers_all_companies(self) -> None:
        chunks = [
            DocumentChunk(
                chunk_id=f"{cid}_p001_c01",
                company_id=cid,
                company=name,
                report_title="Annual Report 2025-26",
                fiscal_year="2025-26",
                pdf_page=1,
                printed_page=None,
                section=None,
                text="About the Report and artificial intelligence overview.",
            )
            for cid, name in (
                ("techm", "Tech Mahindra"),
                ("hcltech", "HCLTech"),
                ("wipro", "Wipro"),
            )
        ]
        selected = select_sample_chunks(chunks, max_pages_per_company=5)
        self.assertEqual({c.company_id for c in selected}, {"techm", "hcltech", "wipro"})


class TestProcessedArtifactsSchema(unittest.TestCase):
    """Schema and data-contract validation against generated processed artifacts."""

    def test_sources_json_validates(self) -> None:
        sources_path = REPO_ROOT / "data" / "processed" / "sources.json"
        if not sources_path.is_file():
            self.skipTest("data/processed/sources.json not generated")
        data = json.loads(sources_path.read_text(encoding="utf-8"))
        resp = SourcesResponse.model_validate(data)
        self.assertTrue(resp.fiscal_year_verified)
        self.assertEqual(
            [s.company_id for s in resp.sources], ["techm", "hcltech", "wipro"]
        )
        for src in resp.sources:
            self.assertEqual(src.fiscal_year, "2025-26")
            self.assertTrue(src.pdf_available)
            self.assertGreater(src.total_pdf_pages or 0, 0)

    def test_sample_and_full_chunks_validate(self) -> None:
        processed_dir = REPO_ROOT / "data" / "processed"
        for filename in ("sample_chunks.jsonl", "chunks.jsonl"):
            path = processed_dir / filename
            if not path.is_file():
                self.skipTest(f"{path} not generated")
            chunks = load_chunks_jsonl(path)
            self.assertGreater(len(chunks), 0)
            ids = [c.chunk_id for c in chunks]
            self.assertEqual(len(ids), len(set(ids)), f"Duplicate chunk_id in {filename}")
            self.assertEqual(
                {c.company_id for c in chunks}, {"techm", "hcltech", "wipro"}
            )
            for chunk in chunks:
                self.assertGreaterEqual(chunk.pdf_page, 1)
                self.assertEqual(chunk.fiscal_year, "2025-26")
                self.assertTrue(chunk.text.strip())
                self.assertFalse(
                    any(
                        (ord(ch) < 32 and ch not in "\n\t")
                        or (127 <= ord(ch) <= 159)
                        or (0xE000 <= ord(ch) <= 0xF8FF)
                        for ch in chunk.text
                    ),
                    f"Unclean control/PUA character in {chunk.chunk_id}",
                )

    def test_extractor_protocol_instantiation(self) -> None:
        extractor = PyPDFiumExtractor()
        self.assertTrue(callable(getattr(extractor, "extract_pages", None)))
        reports_dir = REPO_ROOT / "data" / "reports"
        if (reports_dir / "techm_fy26.pdf").is_file():
            rec = build_source_record("techm", reports_dir=reports_dir)
            self.assertEqual(rec.total_pdf_pages, 683)


if __name__ == "__main__":
    unittest.main()
