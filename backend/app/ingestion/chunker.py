"""Page-aware document chunker and JSONL persistence implementing DocumentIngestor."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Optional, Sequence

from app.schemas import DocumentChunk, PDFExtractor, SourceRecord

from .extractor import PyPDFiumExtractor


def _split_oversized_unit(unit: str, max_chars: int) -> list[str]:
    """Split a single long paragraph/line at sentence or word boundaries."""
    if len(unit) <= max_chars:
        return [unit]

    sentences = re.split(r"(?<=[.!?])\s+", unit)
    if len(sentences) > 1:
        parts: list[str] = []
        buf = ""
        for sent in sentences:
            if len(sent) > max_chars:
                if buf:
                    parts.append(buf)
                    buf = ""
                parts.extend(_split_by_words(sent, max_chars))
                continue
            candidate = f"{buf} {sent}".strip() if buf else sent
            if len(candidate) <= max_chars:
                buf = candidate
            else:
                if buf:
                    parts.append(buf)
                buf = sent
        if buf:
            parts.append(buf)
        return parts

    return _split_by_words(unit, max_chars)


def _split_by_words(text: str, max_chars: int) -> list[str]:
    """Split text at word boundaries, falling back to character slices only if needed."""
    words = text.split()
    if not words:
        return []
    parts: list[str] = []
    buf = ""
    for word in words:
        if len(word) > max_chars:
            if buf:
                parts.append(buf)
                buf = ""
            for i in range(0, len(word), max_chars):
                parts.append(word[i : i + max_chars])
            continue
        candidate = f"{buf} {word}" if buf else word
        if len(candidate) <= max_chars:
            buf = candidate
        else:
            parts.append(buf)
            buf = word
    if buf:
        parts.append(buf)
    return parts


def split_page_text(
    text: str,
    target_chars: int = 1150,
    max_chars: int = 1450,
    overlap_chars: int = 150,
) -> list[str]:
    """Split single-page text into coherent overlapping chunks without crossing pages."""
    cleaned = text.strip()
    if not cleaned:
        return []
    if len(cleaned) <= max_chars:
        return [cleaned]

    # Break into atomic line/paragraph units while preserving table rows cleanly.
    raw_units = [u.strip() for u in cleaned.split("\n") if u.strip()]
    units: list[str] = []
    for unit in raw_units:
        units.extend(_split_oversized_unit(unit, max_chars=target_chars))

    chunks: list[str] = []
    idx = 0
    while idx < len(units):
        current: list[str] = []
        current_len = 0
        start_idx = idx

        while idx < len(units):
            unit = units[idx]
            added_len = len(unit) + (1 if current else 0)
            limit = target_chars if current else max_chars
            if current and current_len + added_len > limit:
                break
            current.append(unit)
            current_len += added_len
            idx += 1

        chunk_text = "\n".join(current).strip()
        if chunk_text:
            chunks.append(chunk_text)

        if idx >= len(units):
            break

        # Carry trailing units within overlap_chars, guaranteeing forward progress.
        if overlap_chars > 0 and idx > start_idx + 1:
            overlap_len = 0
            back_idx = idx
            while back_idx > start_idx + 1:
                candidate_unit = units[back_idx - 1]
                if overlap_len + len(candidate_unit) + 1 > overlap_chars:
                    break
                overlap_len += len(candidate_unit) + 1
                back_idx -= 1
            if back_idx < idx:
                idx = back_idx

    return chunks


class ReportIngestor:
    """DocumentIngestor implementation producing validated page-aware DocumentChunks."""

    def __init__(
        self,
        extractor: Optional[PDFExtractor] = None,
        target_chars: int = 1150,
        max_chars: int = 1450,
        overlap_chars: int = 150,
    ) -> None:
        self._extractor: PDFExtractor = extractor or PyPDFiumExtractor()
        self._target_chars = target_chars
        self._max_chars = max_chars
        self._overlap_chars = overlap_chars

    def ingest_report(
        self,
        pdf_path: Path,
        source: SourceRecord,
    ) -> list[DocumentChunk]:
        """Process one PDF into validated page-aware DocumentChunk records."""
        if not source.report_title:
            raise ValueError(
                f"SourceRecord for {source.company_id!r} must include a verified report_title"
            )

        pages = self._extractor.extract_pages(pdf_path)
        chunks: list[DocumentChunk] = []

        for page in pages:
            pdf_page = int(page["pdf_page"])
            raw_text = str(page.get("text") or "")
            printed_page_raw = page.get("printed_page")
            section_raw = page.get("section")
            printed_page = str(printed_page_raw) if printed_page_raw else None
            section = str(section_raw) if section_raw else None

            page_chunks = split_page_text(
                raw_text,
                target_chars=self._target_chars,
                max_chars=self._max_chars,
                overlap_chars=self._overlap_chars,
            )
            for c_idx, chunk_text in enumerate(page_chunks, start=1):
                chunk_id = f"{source.company_id}_p{pdf_page:03d}_c{c_idx:02d}"
                chunks.append(
                    DocumentChunk(
                        chunk_id=chunk_id,
                        company_id=source.company_id,
                        company=source.company,
                        report_title=source.report_title,
                        fiscal_year=source.fiscal_year,
                        pdf_page=pdf_page,
                        printed_page=printed_page,
                        section=section,
                        text=chunk_text,
                    )
                )

        return chunks

    def write_chunks_jsonl(
        self,
        chunks: Sequence[DocumentChunk],
        output_path: Path,
    ) -> Path:
        """Persist DocumentChunk records as UTF-8 JSONL."""
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with output_path.open("w", encoding="utf-8", newline="\n") as fh:
            for chunk in chunks:
                fh.write(
                    json.dumps(chunk.model_dump(mode="json"), ensure_ascii=False)
                    + "\n"
                )
        return output_path


def load_chunks_jsonl(input_path: Path) -> list[DocumentChunk]:
    """Load and schema-validate DocumentChunk records from UTF-8 JSONL."""
    records: list[DocumentChunk] = []
    with input_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            stripped = line.strip()
            if not stripped:
                continue
            records.append(DocumentChunk.model_validate_json(stripped))
    return records
