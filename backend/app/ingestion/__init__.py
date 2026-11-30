"""PDF ingestion and document processing package."""

from .chunker import ReportIngestor, load_chunks_jsonl, split_page_text
from .extractor import PyPDFiumExtractor
from .metadata import (
    COMPANY_REPORT_SPECS,
    VERIFIED_FISCAL_YEAR,
    CompanyReportSpec,
    build_source_record,
    build_sources_response,
    write_sources_json,
)

__all__ = [
    "COMPANY_REPORT_SPECS",
    "VERIFIED_FISCAL_YEAR",
    "CompanyReportSpec",
    "PyPDFiumExtractor",
    "ReportIngestor",
    "build_source_record",
    "build_sources_response",
    "load_chunks_jsonl",
    "split_page_text",
    "write_sources_json",
]
