"""End-to-end document ingestion pipeline for FinLens AI."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Iterable, Optional

from app.schemas import CompanyId, DocumentChunk, SourceRecord, SourcesResponse

from .chunker import ReportIngestor, load_chunks_jsonl
from .metadata import build_sources_response, write_sources_json

DEFAULT_REPORTS_DIR = Path("data/reports")
DEFAULT_PROCESSED_DIR = Path("data/processed")


def select_sample_chunks(
    chunks: Iterable[DocumentChunk],
    max_pages_per_company: int = 20,
) -> list[DocumentChunk]:
    """Select verified, high-signal sample pages per company for RAG smoke testing."""
    priority_keywords = (
        "about the report",
        "chairperson",
        "chairman",
        "ceo",
        "artificial intelligence",
        "agentic",
        "generative ai",
        "management discussion",
        "revenue from operations",
        "consolidated statement of profit",
        "consolidated statements of profit",
        "consolidated balance sheet",
        "sustainability",
        "corporate governance",
    )

    by_company: dict[CompanyId, dict[int, list[DocumentChunk]]] = {}
    for chunk in chunks:
        by_company.setdefault(chunk.company_id, {}).setdefault(
            chunk.pdf_page, []
        ).append(chunk)

    selected: list[DocumentChunk] = []
    for cid in ("techm", "hcltech", "wipro"):
        page_map = by_company.get(cid, {})
        if not page_map:
            continue

        chosen_pages: list[int] = []
        chosen_set: set[int] = set()

        # Always include early overview pages if present
        for page_num in sorted(page_map)[:4]:
            chosen_pages.append(page_num)
            chosen_set.add(page_num)

        # Pick first matching page for each key topic/financial statement area
        for kw in priority_keywords:
            if len(chosen_pages) >= max_pages_per_company:
                break
            for page_num in sorted(page_map):
                if page_num in chosen_set:
                    continue
                combined = " ".join(c.text.lower() for c in page_map[page_num])
                if kw in combined:
                    chosen_pages.append(page_num)
                    chosen_set.add(page_num)
                    break

        for page_num in sorted(chosen_pages):
            selected.extend(page_map[page_num])

    return selected


def run_ingestion(
    reports_dir: Path = DEFAULT_REPORTS_DIR,
    processed_dir: Path = DEFAULT_PROCESSED_DIR,
    sample_only: bool = False,
    company_ids: Optional[list[CompanyId]] = None,
) -> tuple[SourcesResponse, list[DocumentChunk], list[DocumentChunk]]:
    """Verify sources, ingest annual report PDFs, and write processed artifacts."""
    sources_response = build_sources_response(reports_dir=reports_dir, inspect_pages=True)
    write_sources_json(sources_response, processed_dir / "sources.json")

    ingestor = ReportIngestor()
    target_ids = set(company_ids) if company_ids else {"techm", "hcltech", "wipro"}

    all_chunks: list[DocumentChunk] = []
    for source in sources_response.sources:
        if source.company_id not in target_ids:
            continue
        if not source.pdf_available:
            raise FileNotFoundError(
                f"Expected annual report PDF missing: {reports_dir / source.pdf_filename}"
            )
        pdf_path = reports_dir / source.pdf_filename
        company_chunks = ingestor.ingest_report(pdf_path=pdf_path, source=source)
        all_chunks.extend(company_chunks)

    sample_chunks = select_sample_chunks(all_chunks)
    ingestor.write_chunks_jsonl(sample_chunks, processed_dir / "sample_chunks.jsonl")

    if not sample_only:
        ingestor.write_chunks_jsonl(all_chunks, processed_dir / "chunks.jsonl")

    return sources_response, sample_chunks, all_chunks


def main(argv: Optional[list[str]] = None) -> int:
    """CLI entrypoint for document ingestion."""
    parser = argparse.ArgumentParser(description="Run FinLens AI PDF document ingestion.")
    parser.add_argument(
        "--reports-dir",
        type=Path,
        default=DEFAULT_REPORTS_DIR,
        help="Directory containing annual report PDFs.",
    )
    parser.add_argument(
        "--processed-dir",
        type=Path,
        default=DEFAULT_PROCESSED_DIR,
        help="Output directory for JSONL chunks and sources.json.",
    )
    parser.add_argument(
        "--sample-only",
        action="store_true",
        help="Write only sources.json and sample_chunks.jsonl.",
    )
    args = parser.parse_args(argv)

    sources_resp, sample_chunks, all_chunks = run_ingestion(
        reports_dir=args.reports_dir,
        processed_dir=args.processed_dir,
        sample_only=args.sample_only,
    )
    # Round-trip validate written sample_chunks.jsonl
    validated_sample = load_chunks_jsonl(args.processed_dir / "sample_chunks.jsonl")
    print(
        f"Verified fiscal_year={sources_resp.sources[0].fiscal_year} "
        f"(all_available={sources_resp.fiscal_year_verified})"
    )
    print(f"Wrote {len(validated_sample)} sample chunks to {args.processed_dir / 'sample_chunks.jsonl'}")
    if not args.sample_only:
        print(f"Wrote {len(all_chunks)} total chunks to {args.processed_dir / 'chunks.jsonl'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
