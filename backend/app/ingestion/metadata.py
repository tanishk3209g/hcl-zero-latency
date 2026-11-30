"""Verified source metadata and report registry for FinLens AI annual reports."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

import pypdfium2

from app.schemas import COMPANY_NAMES, CompanyId, SourceRecord, SourcesResponse


VERIFIED_FISCAL_YEAR = "2025-26"


@dataclass(frozen=True)
class CompanyReportSpec:
    """Verified configuration for an official annual report PDF."""

    company_id: CompanyId
    company: str
    pdf_filename: str
    report_title: str
    fiscal_year: str
    pdf_url: str


COMPANY_REPORT_SPECS: Mapping[CompanyId, CompanyReportSpec] = {
    "techm": CompanyReportSpec(
        company_id="techm",
        company=COMPANY_NAMES["techm"],
        pdf_filename="techm_fy26.pdf",
        report_title="Integrated Annual Report 2025-26",
        fiscal_year=VERIFIED_FISCAL_YEAR,
        pdf_url="/api/reports/techm",
    ),
    "hcltech": CompanyReportSpec(
        company_id="hcltech",
        company=COMPANY_NAMES["hcltech"],
        pdf_filename="hcltech_fy26.pdf",
        report_title="HCLTech Integrated Annual Report 2025-26",
        fiscal_year=VERIFIED_FISCAL_YEAR,
        pdf_url="/api/reports/hcltech",
    ),
    "wipro": CompanyReportSpec(
        company_id="wipro",
        company=COMPANY_NAMES["wipro"],
        pdf_filename="wipro_fy26.pdf",
        report_title="Wipro Integrated Annual Report 2025-26",
        fiscal_year=VERIFIED_FISCAL_YEAR,
        pdf_url="/api/reports/wipro",
    ),
}


def inspect_pdf_page_count(pdf_path: Path) -> int:
    """Return physical PDF page count using PDFium."""
    doc = pypdfium2.PdfDocument(str(pdf_path))
    try:
        return len(doc)
    finally:
        doc.close()


def build_source_record(
    company_id: CompanyId,
    reports_dir: Path,
    inspect_pages: bool = True,
) -> SourceRecord:
    """Build a validated SourceRecord for one company from local PDF files."""
    spec = COMPANY_REPORT_SPECS[company_id]
    pdf_path = reports_dir / spec.pdf_filename
    pdf_available = pdf_path.is_file()
    total_pages = (
        inspect_pdf_page_count(pdf_path) if (pdf_available and inspect_pages) else None
    )
    return SourceRecord(
        company_id=spec.company_id,
        company=spec.company,
        report_title=spec.report_title,
        fiscal_year=spec.fiscal_year,
        official_url=None,
        download_date=None,
        pdf_filename=spec.pdf_filename,
        total_pdf_pages=total_pages,
        pdf_available=pdf_available,
        pdf_url=spec.pdf_url,
    )


def build_sources_response(
    reports_dir: Path,
    inspect_pages: bool = True,
) -> SourcesResponse:
    """Build a SourcesResponse across all three companies."""
    sources = [
        build_source_record(cid, reports_dir=reports_dir, inspect_pages=inspect_pages)
        for cid in ("techm", "hcltech", "wipro")
    ]
    all_available = all(src.pdf_available for src in sources)
    return SourcesResponse(
        fiscal_year_verified=all_available,
        sources=sources,
    )


def write_sources_json(
    sources_response: SourcesResponse,
    output_path: Path,
) -> Path:
    """Persist validated SourcesResponse JSON to disk."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(sources_response.model_dump(mode="json"), indent=2, ensure_ascii=False)
        + "\n",
        encoding="utf-8",
    )
    return output_path
