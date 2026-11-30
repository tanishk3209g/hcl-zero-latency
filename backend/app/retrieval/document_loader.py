"""Document loader and corpus validation utilities for FinLens AI retrieval."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Literal, Optional, Sequence

from pydantic import ValidationError

from app.schemas import DocumentChunk

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_PROCESSED_DIR = Path("data/processed")
DEFAULT_CHUNKS_PATH = DEFAULT_PROCESSED_DIR / "chunks.jsonl"
DEFAULT_SAMPLE_CHUNKS_PATH = DEFAULT_PROCESSED_DIR / "sample_chunks.jsonl"
DEFAULT_INDEXES_DIR = Path("data/indexes")


def get_repo_root() -> Path:
    """Return the repository root directory."""
    return REPO_ROOT


def resolve_repo_path(
    path: Optional[Path | str] = None,
    default_relative: Path = DEFAULT_CHUNKS_PATH,
) -> Path:
    """Resolve a path relative to the current directory or repository root."""
    if path is None:
        return REPO_ROOT / default_relative

    candidate = Path(path)
    if candidate.is_absolute():
        return candidate

    cwd_candidate = Path.cwd() / candidate
    if cwd_candidate.exists():
        return cwd_candidate.resolve()
    return (REPO_ROOT / candidate).resolve()


def load_chunks(
    path: Optional[Path | str] = None,
    *,
    corpus: Literal["full", "sample"] = "full",
) -> list[DocumentChunk]:
    """Load and validate DocumentChunk records from a JSONL file.

    Args:
        path: Optional explicit or repository-relative path to a JSONL file.
        corpus: Corpus selector used when ``path`` is omitted (``"full"`` or ``"sample"``).

    Returns:
        Validated list of ``DocumentChunk`` records preserving original metadata.

    Raises:
        FileNotFoundError: If the target JSONL file does not exist.
        ValueError: If the file is empty, malformed JSON, fails schema validation,
            or contains duplicate ``chunk_id`` values.
    """
    default_rel = (
        DEFAULT_SAMPLE_CHUNKS_PATH if corpus == "sample" else DEFAULT_CHUNKS_PATH
    )
    resolved_path = resolve_repo_path(path, default_relative=default_rel)

    if not resolved_path.exists() or not resolved_path.is_file():
        raise FileNotFoundError(f"Chunks JSONL file not found: {resolved_path}")

    chunks: list[DocumentChunk] = []
    seen_ids: set[str] = set()

    with resolved_path.open("r", encoding="utf-8") as handle:
        for line_no, raw_line in enumerate(handle, start=1):
            stripped = raw_line.strip()
            if not stripped:
                continue

            try:
                payload = json.loads(stripped)
            except json.JSONDecodeError as exc:
                raise ValueError(
                    f"Malformed JSON at {resolved_path}:{line_no}: {exc.msg}"
                ) from exc

            if not isinstance(payload, dict):
                raise ValueError(
                    f"Expected JSON object at {resolved_path}:{line_no}, "
                    f"got {type(payload).__name__}"
                )

            try:
                chunk = DocumentChunk.model_validate(payload)
            except ValidationError as exc:
                raise ValueError(
                    f"Invalid DocumentChunk at {resolved_path}:{line_no}: {exc}"
                ) from exc

            if chunk.chunk_id in seen_ids:
                raise ValueError(
                    f"Duplicate chunk_id {chunk.chunk_id!r} at {resolved_path}:{line_no}"
                )

            seen_ids.add(chunk.chunk_id)
            chunks.append(chunk)

    if not chunks:
        raise ValueError(f"Chunks JSONL file contains no records: {resolved_path}")

    return chunks


def load_sample_chunks(path: Optional[Path | str] = None) -> list[DocumentChunk]:
    """Load and validate the sample corpus JSONL file."""
    return load_chunks(path=path, corpus="sample")


def compute_corpus_fingerprint(chunks: Sequence[DocumentChunk]) -> str:
    """Compute a deterministic SHA-256 fingerprint over validated DocumentChunk records."""
    hasher = hashlib.sha256()
    hasher.update(str(len(chunks)).encode("utf-8"))
    for chunk in chunks:
        record = (
            chunk.chunk_id,
            chunk.company_id,
            chunk.company,
            chunk.report_title,
            chunk.fiscal_year,
            chunk.pdf_page,
            chunk.printed_page,
            chunk.section,
            chunk.text,
        )
        hasher.update(
            json.dumps(record, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        )
        hasher.update(b"\n")
    return hasher.hexdigest()
