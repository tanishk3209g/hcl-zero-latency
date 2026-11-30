"""Sentence-Transformers MiniLM embedding provider with token-aware passage splitting."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable, Optional, Sequence

import numpy as np
from sentence_transformers import SentenceTransformer

from app.schemas import DocumentChunk

DEFAULT_EMBEDDING_MODEL = "all-MiniLM-L6-v2"
DEFAULT_EMBEDDING_DIM = 384
DEFAULT_MAX_SEQ_LENGTH = 256
DEFAULT_PASSAGE_OVERLAP_TOKENS = 32
DEFAULT_BATCH_SIZE = 64


@dataclass(frozen=True)
class EmbeddingPassage:
    """Embedding-sized passage mapped back to its original parent DocumentChunk."""

    passage_id: str
    parent_chunk_id: str
    passage_index: int
    passage_count: int
    text: str
    chunk: DocumentChunk


def _split_long_unit(
    unit: str,
    count_tokens: Callable[[str], int],
    max_tokens: int,
) -> list[str]:
    """Split a single text unit that exceeds ``max_tokens`` along words or characters."""
    words = unit.split()
    if len(words) > 1:
        pieces: list[str] = []
        current_words: list[str] = []
        for word in words:
            candidate = " ".join([*current_words, word])
            if current_words and count_tokens(candidate) > max_tokens:
                pieces.append(" ".join(current_words))
                current_words = [word]
            else:
                current_words.append(word)
        if current_words:
            pieces.append(" ".join(current_words))

        final_pieces: list[str] = []
        for piece in pieces:
            if count_tokens(piece) <= max_tokens:
                final_pieces.append(piece)
            else:
                final_pieces.extend(_split_by_chars(piece, count_tokens, max_tokens))
        return final_pieces

    return _split_by_chars(unit, count_tokens, max_tokens)


def _split_by_chars(
    text: str,
    count_tokens: Callable[[str], int],
    max_tokens: int,
) -> list[str]:
    """Fallback binary-search character splitter for unspaced strings exceeding ``max_tokens``."""
    pieces: list[str] = []
    start = 0
    n = len(text)
    while start < n:
        low = 1
        high = n - start
        best = 1
        while low <= high:
            mid = (low + high) // 2
            if count_tokens(text[start : start + mid]) <= max_tokens:
                best = mid
                low = mid + 1
            else:
                high = mid - 1
        pieces.append(text[start : start + best])
        start += best
    return pieces


def split_chunk_for_embedding(
    chunk: DocumentChunk,
    count_tokens: Callable[[str], int],
    *,
    max_seq_length: int = DEFAULT_MAX_SEQ_LENGTH,
    overlap_tokens: int = DEFAULT_PASSAGE_OVERLAP_TOKENS,
) -> list[EmbeddingPassage]:
    """Split a DocumentChunk into token-bounded embedding passages without truncation.

    Preserves the parent ``DocumentChunk`` reference and original metadata on every
    emitted ``EmbeddingPassage``.
    """
    if max_seq_length < 16:
        raise ValueError(f"max_seq_length must be >= 16, got {max_seq_length}")
    if overlap_tokens < 0 or overlap_tokens >= max_seq_length:
        raise ValueError(
            f"overlap_tokens must be in [0, {max_seq_length - 1}], got {overlap_tokens}"
        )

    text = chunk.text
    if count_tokens(text) <= max_seq_length:
        return [
            EmbeddingPassage(
                passage_id=f"{chunk.chunk_id}__p00",
                parent_chunk_id=chunk.chunk_id,
                passage_index=0,
                passage_count=1,
                text=text,
                chunk=chunk,
            )
        ]

    # Split into line-level units first, breaking overly long lines by word/char.
    raw_lines = [line for line in text.splitlines() if line.strip()]
    if not raw_lines:
        raw_lines = [text]

    units: list[str] = []
    for line in raw_lines:
        if count_tokens(line) <= max_seq_length:
            units.append(line)
        else:
            units.extend(_split_long_unit(line, count_tokens, max_seq_length))

    passage_texts: list[str] = []
    current_units: list[str] = []

    for unit in units:
        candidate = "\n".join([*current_units, unit]) if current_units else unit
        if current_units and count_tokens(candidate) > max_seq_length:
            passage_texts.append("\n".join(current_units))

            # Carry trailing units as overlap up to overlap_tokens while ensuring room for `unit`.
            overlap_units: list[str] = []
            if overlap_tokens > 0:
                for prev_unit in reversed(current_units):
                    trial_overlap = "\n".join([prev_unit, *overlap_units])
                    trial_with_next = "\n".join([trial_overlap, unit])
                    if (
                        count_tokens(trial_overlap) <= overlap_tokens
                        and count_tokens(trial_with_next) <= max_seq_length
                    ):
                        overlap_units.insert(0, prev_unit)
                    else:
                        break
            current_units = [*overlap_units, unit]
        else:
            current_units.append(unit)

    if current_units:
        passage_texts.append("\n".join(current_units))

    total = len(passage_texts)
    return [
        EmbeddingPassage(
            passage_id=f"{chunk.chunk_id}__p{idx:02d}",
            parent_chunk_id=chunk.chunk_id,
            passage_index=idx,
            passage_count=total,
            text=passage_text,
            chunk=chunk,
        )
        for idx, passage_text in enumerate(passage_texts)
    ]


class MiniLMEmbeddingProvider:
    """Reusable SentenceTransformer embedding provider for ``all-MiniLM-L6-v2``."""

    def __init__(
        self,
        model_name: str = DEFAULT_EMBEDDING_MODEL,
        *,
        batch_size: int = DEFAULT_BATCH_SIZE,
        max_seq_length: Optional[int] = None,
        local_files_only: Optional[bool] = None,
        device: Optional[str] = None,
    ) -> None:
        if batch_size <= 0:
            raise ValueError(f"batch_size must be positive, got {batch_size}")

        self.model_name = model_name
        self.batch_size = batch_size

        load_start = time.perf_counter()
        self._model = self._load_model(
            model_name=model_name,
            local_files_only=local_files_only,
            device=device,
        )
        self.load_time_seconds: float = time.perf_counter() - load_start

        if max_seq_length is not None:
            self._model.max_seq_length = max_seq_length

        self.max_seq_length: int = int(self._model.max_seq_length)
        dim = self._model.get_embedding_dimension()
        if dim is None:
            raise RuntimeError(f"Could not determine embedding dimension for {model_name}")
        self.dimension: int = int(dim)

        self.last_embed_time_seconds: float = 0.0
        self.total_embed_time_seconds: float = 0.0

    @staticmethod
    def _load_model(
        *,
        model_name: str,
        local_files_only: Optional[bool],
        device: Optional[str],
    ) -> SentenceTransformer:
        kwargs: dict[str, object] = {}
        if device is not None:
            kwargs["device"] = device

        if local_files_only is not None:
            return SentenceTransformer(
                model_name,
                local_files_only=local_files_only,
                **kwargs,
            )

        # Prefer cached local model so offline runs never stall or fail unnecessarily.
        try:
            return SentenceTransformer(model_name, local_files_only=True, **kwargs)
        except OSError:
            return SentenceTransformer(model_name, local_files_only=False, **kwargs)

    def count_tokens(self, text: str) -> int:
        """Count untruncated model tokens including special tokens ([CLS], [SEP])."""
        return len(self._model.tokenizer.tokenize(text)) + 2

    def prepare_passages(
        self,
        chunks: Sequence[DocumentChunk],
        *,
        overlap_tokens: int = DEFAULT_PASSAGE_OVERLAP_TOKENS,
    ) -> list[EmbeddingPassage]:
        """Split any chunk exceeding ``max_seq_length`` into bounded embedding passages."""
        passages: list[EmbeddingPassage] = []
        for chunk in chunks:
            passages.extend(
                split_chunk_for_embedding(
                    chunk,
                    self.count_tokens,
                    max_seq_length=self.max_seq_length,
                    overlap_tokens=overlap_tokens,
                )
            )
        return passages

    def embed_numpy(
        self,
        texts: Sequence[str],
        *,
        batch_size: Optional[int] = None,
    ) -> tuple[np.ndarray, float]:
        """Generate normalized float32 embeddings as a NumPy array and return elapsed seconds."""
        if not texts:
            return np.empty((0, self.dimension), dtype=np.float32), 0.0

        effective_batch_size = batch_size if batch_size is not None else self.batch_size
        if effective_batch_size <= 0:
            raise ValueError(f"batch_size must be positive, got {effective_batch_size}")

        start = time.perf_counter()
        vectors = self._model.encode(
            list(texts),
            batch_size=effective_batch_size,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        elapsed = time.perf_counter() - start
        vectors_f32 = np.asarray(vectors, dtype=np.float32)

        self.last_embed_time_seconds = elapsed
        self.total_embed_time_seconds += elapsed
        return vectors_f32, elapsed

    def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        """Generate normalized dense vectors matching the ``EmbeddingProvider`` protocol."""
        vectors_f32, _ = self.embed_numpy(texts)
        return vectors_f32.tolist()
