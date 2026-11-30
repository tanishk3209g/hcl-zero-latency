"""Qdrant persistent local vector store with fingerprint-checked index reuse."""

from __future__ import annotations

import gc
import json
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional, Sequence

from qdrant_client import QdrantClient, models

from app.schemas import CompanyId, DocumentChunk

from .bm25_retriever import ScoredChunk
from .document_loader import (
    DEFAULT_INDEXES_DIR,
    compute_corpus_fingerprint,
    resolve_repo_path,
)
from .embedding_provider import (
    DEFAULT_EMBEDDING_DIM,
    DEFAULT_PASSAGE_OVERLAP_TOKENS,
    MiniLMEmbeddingProvider,
)

DEFAULT_QDRANT_DIR = DEFAULT_INDEXES_DIR / "qdrant"
DEFAULT_MANIFESTS_DIR = DEFAULT_INDEXES_DIR / "manifests"
SAMPLE_COLLECTION_NAME = "finlens_sample_chunks"
FULL_COLLECTION_NAME = "finlens_chunks"
DEFAULT_UPSERT_BATCH_SIZE = 128

_QDRANT_CLIENTS: dict[Path, QdrantClient] = {}


def get_qdrant_client(storage_path: Optional[Path | str] = None) -> QdrantClient:
    """Return a single reusable local persistent QdrantClient per storage directory."""
    resolved = resolve_repo_path(storage_path, default_relative=DEFAULT_QDRANT_DIR).resolve()
    client = _QDRANT_CLIENTS.get(resolved)
    if client is None:
        resolved.mkdir(parents=True, exist_ok=True)
        client = QdrantClient(path=str(resolved))
        _QDRANT_CLIENTS[resolved] = client
    return client


def close_qdrant_clients(storage_path: Optional[Path | str] = None) -> None:
    """Close cached local Qdrant client(s) cleanly (primarily for test teardown)."""
    if storage_path is not None:
        resolved = resolve_repo_path(storage_path, default_relative=DEFAULT_QDRANT_DIR).resolve()
        client = _QDRANT_CLIENTS.pop(resolved, None)
        if client is not None:
            client.close()
        gc.collect()
        return

    for path_key in list(_QDRANT_CLIENTS.keys()):
        client = _QDRANT_CLIENTS.pop(path_key)
        client.close()
    gc.collect()


def passage_point_id(passage_id: str) -> str:
    """Derive a deterministic UUID point ID from a chunk or passage identifier."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"finlens-ai:{passage_id}"))


def collection_name_for_corpus(corpus: str) -> str:
    """Return the canonical Qdrant collection name for ``sample`` or ``full`` corpus."""
    if corpus == "sample":
        return SAMPLE_COLLECTION_NAME
    if corpus == "full":
        return FULL_COLLECTION_NAME
    raise ValueError(f"Unsupported corpus selector: {corpus!r}")


@dataclass(frozen=True)
class IndexBuildReport:
    """Summary of index creation or reuse for reporting and verification."""

    collection_name: str
    reused: bool
    chunk_count: int
    passage_count: int
    vector_count: int
    embedding_model: str
    vector_dim: int
    distance: str
    corpus_fingerprint: str
    embedding_time_seconds: float
    indexing_time_seconds: float


class QdrantVectorStore:
    """Local persistent Qdrant store supporting passage indexing and semantic search."""

    def __init__(
        self,
        embedding_provider: MiniLMEmbeddingProvider,
        *,
        collection_name: str = FULL_COLLECTION_NAME,
        storage_path: Optional[Path | str] = None,
        manifests_dir: Optional[Path | str] = None,
        overlap_tokens: int = DEFAULT_PASSAGE_OVERLAP_TOKENS,
        upsert_batch_size: int = DEFAULT_UPSERT_BATCH_SIZE,
        client: Optional[QdrantClient] = None,
    ) -> None:
        if upsert_batch_size <= 0:
            raise ValueError(f"upsert_batch_size must be positive, got {upsert_batch_size}")

        self.embedding_provider = embedding_provider
        self.collection_name = collection_name
        self.overlap_tokens = overlap_tokens
        self.upsert_batch_size = upsert_batch_size

        self.storage_path: Optional[Path]
        if client is not None:
            self._client = client
            self.storage_path = (
                resolve_repo_path(storage_path, default_relative=DEFAULT_QDRANT_DIR).resolve()
                if storage_path is not None
                else None
            )
        else:
            self.storage_path = resolve_repo_path(
                storage_path, default_relative=DEFAULT_QDRANT_DIR
            ).resolve()
            self._client = get_qdrant_client(self.storage_path)

        if manifests_dir is not None:
            self._manifests_dir = resolve_repo_path(
                manifests_dir, default_relative=DEFAULT_MANIFESTS_DIR
            ).resolve()
        elif self.storage_path is not None:
            self._manifests_dir = self.storage_path.parent / "manifests"
        else:
            self._manifests_dir = resolve_repo_path(
                None, default_relative=DEFAULT_MANIFESTS_DIR
            ).resolve()

        self.last_index_report: Optional[IndexBuildReport] = None

    @property
    def client(self) -> QdrantClient:
        """Return the underlying reusable QdrantClient."""
        return self._client

    @property
    def manifest_path(self) -> Path:
        """Return the path to this collection's index manifest JSON."""
        return self._manifests_dir / f"{self.collection_name}.json"

    def _read_manifest(self) -> Optional[dict[str, Any]]:
        if not self.manifest_path.is_file():
            return None
        try:
            data = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        return data if isinstance(data, dict) else None

    def _write_manifest(self, report: IndexBuildReport) -> None:
        self._manifests_dir.mkdir(parents=True, exist_ok=True)
        payload = {
            "collection_name": report.collection_name,
            "corpus_fingerprint": report.corpus_fingerprint,
            "chunk_count": report.chunk_count,
            "passage_count": report.passage_count,
            "vector_count": report.vector_count,
            "embedding_model": report.embedding_model,
            "vector_dim": report.vector_dim,
            "distance": report.distance,
            "max_seq_length": self.embedding_provider.max_seq_length,
            "overlap_tokens": self.overlap_tokens,
            "embedding_time_seconds": report.embedding_time_seconds,
            "indexing_time_seconds": report.indexing_time_seconds,
        }
        tmp_path = self.manifest_path.with_suffix(".json.tmp")
        tmp_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        tmp_path.replace(self.manifest_path)

    def _collection_matches_config(self) -> bool:
        if not self._client.collection_exists(self.collection_name):
            return False
        info = self._client.get_collection(self.collection_name)
        vectors_cfg = info.config.params.vectors
        if not isinstance(vectors_cfg, models.VectorParams):
            return False
        return (
            vectors_cfg.size == self.embedding_provider.dimension
            and vectors_cfg.distance == models.Distance.COSINE
        )

    def can_reuse_index(self, corpus_fingerprint: str, chunk_count: int) -> bool:
        """Return True only if collection, vector params, count, and manifest all match."""
        manifest = self._read_manifest()
        if manifest is None:
            return False

        if manifest.get("collection_name") != self.collection_name:
            return False
        if manifest.get("corpus_fingerprint") != corpus_fingerprint:
            return False
        if manifest.get("chunk_count") != chunk_count:
            return False
        if manifest.get("embedding_model") != self.embedding_provider.model_name:
            return False
        if manifest.get("vector_dim") != self.embedding_provider.dimension:
            return False
        if manifest.get("distance") != "COSINE":
            return False
        if manifest.get("max_seq_length") != self.embedding_provider.max_seq_length:
            return False
        if manifest.get("overlap_tokens") != self.overlap_tokens:
            return False

        if not self._collection_matches_config():
            return False

        expected_vectors = manifest.get("vector_count")
        actual_count = self._client.count(
            collection_name=self.collection_name,
            exact=True,
        ).count
        return isinstance(expected_vectors, int) and actual_count == expected_vectors

    def ensure_indexed(
        self,
        chunks: Sequence[DocumentChunk],
        *,
        force_rebuild: bool = False,
    ) -> IndexBuildReport:
        """Reuse an existing valid Qdrant index or build/rebuild it from ``chunks``."""
        if not chunks:
            raise ValueError("Cannot index an empty sequence of DocumentChunk records.")
        if self.embedding_provider.dimension != DEFAULT_EMBEDDING_DIM:
            raise ValueError(
                f"Expected embedding dimension {DEFAULT_EMBEDDING_DIM}, "
                f"got {self.embedding_provider.dimension}"
            )

        corpus_fingerprint = compute_corpus_fingerprint(chunks)
        if not force_rebuild and self.can_reuse_index(corpus_fingerprint, len(chunks)):
            manifest = self._read_manifest() or {}
            report = IndexBuildReport(
                collection_name=self.collection_name,
                reused=True,
                chunk_count=len(chunks),
                passage_count=int(manifest.get("passage_count", len(chunks))),
                vector_count=int(manifest.get("vector_count", len(chunks))),
                embedding_model=self.embedding_provider.model_name,
                vector_dim=self.embedding_provider.dimension,
                distance="COSINE",
                corpus_fingerprint=corpus_fingerprint,
                embedding_time_seconds=0.0,
                indexing_time_seconds=0.0,
            )
            self.last_index_report = report
            return report

        index_start = time.perf_counter()

        if self._client.collection_exists(self.collection_name):
            self._client.delete_collection(self.collection_name)

        self._client.create_collection(
            collection_name=self.collection_name,
            vectors_config=models.VectorParams(
                size=self.embedding_provider.dimension,
                distance=models.Distance.COSINE,
            ),
        )

        passages = self.embedding_provider.prepare_passages(
            chunks,
            overlap_tokens=self.overlap_tokens,
        )
        vectors, embed_seconds = self.embedding_provider.embed_numpy(
            [p.text for p in passages]
        )

        total = len(passages)
        for start in range(0, total, self.upsert_batch_size):
            end = min(start + self.upsert_batch_size, total)
            points = []
            for passage, vector in zip(passages[start:end], vectors[start:end]):
                chunk = passage.chunk
                points.append(
                    models.PointStruct(
                        id=passage_point_id(passage.passage_id),
                        vector=vector.tolist(),
                        payload={
                            "chunk_id": chunk.chunk_id,
                            "parent_chunk_id": passage.parent_chunk_id,
                            "passage_id": passage.passage_id,
                            "passage_index": passage.passage_index,
                            "passage_count": passage.passage_count,
                            "company_id": chunk.company_id,
                            "company": chunk.company,
                            "report_title": chunk.report_title,
                            "fiscal_year": chunk.fiscal_year,
                            "pdf_page": chunk.pdf_page,
                            "printed_page": chunk.printed_page,
                            "section": chunk.section,
                            "text": chunk.text,
                            "passage_text": passage.text,
                        },
                    )
                )
            self._client.upsert(
                collection_name=self.collection_name,
                points=points,
                wait=True,
            )

        actual_count = self._client.count(
            collection_name=self.collection_name,
            exact=True,
        ).count
        indexing_seconds = time.perf_counter() - index_start

        report = IndexBuildReport(
            collection_name=self.collection_name,
            reused=False,
            chunk_count=len(chunks),
            passage_count=len(passages),
            vector_count=actual_count,
            embedding_model=self.embedding_provider.model_name,
            vector_dim=self.embedding_provider.dimension,
            distance="COSINE",
            corpus_fingerprint=corpus_fingerprint,
            embedding_time_seconds=embed_seconds,
            indexing_time_seconds=indexing_seconds,
        )
        self._write_manifest(report)
        self.last_index_report = report
        return report

    def count_vectors(self) -> int:
        """Return exact number of vectors stored in the collection."""
        if not self._client.collection_exists(self.collection_name):
            return 0
        return int(
            self._client.count(collection_name=self.collection_name, exact=True).count
        )

    @staticmethod
    def _build_company_filter(
        company_ids: Optional[Sequence[CompanyId]],
    ) -> Optional[models.Filter]:
        if company_ids is None:
            return None
        unique_ids = list(dict.fromkeys(company_ids))
        if not unique_ids:
            return None
        if len(unique_ids) == 1:
            condition = models.FieldCondition(
                key="company_id",
                match=models.MatchValue(value=unique_ids[0]),
            )
        else:
            condition = models.FieldCondition(
                key="company_id",
                match=models.MatchAny(any=unique_ids),
            )
        return models.Filter(must=[condition])

    @staticmethod
    def _chunk_from_payload(payload: dict[str, Any]) -> DocumentChunk:
        return DocumentChunk(
            chunk_id=payload["chunk_id"],
            company_id=payload["company_id"],
            company=payload["company"],
            report_title=payload["report_title"],
            fiscal_year=payload["fiscal_year"],
            pdf_page=payload["pdf_page"],
            printed_page=payload.get("printed_page"),
            section=payload.get("section"),
            text=payload["text"],
        )

    def retrieve_with_scores(
        self,
        query: str,
        top_k: int = 10,
        company_ids: Optional[Sequence[CompanyId]] = None,
    ) -> list[ScoredChunk]:
        """Run cosine semantic search and deduplicate retrieved passages by parent chunk_id."""
        if top_k <= 0 or not query or not query.strip():
            return []
        if company_ids is not None and len(company_ids) == 0:
            return []
        if not self._client.collection_exists(self.collection_name):
            raise RuntimeError(
                f"Qdrant collection {self.collection_name!r} does not exist. "
                "Call ensure_indexed() before querying."
            )

        vectors, _ = self.embedding_provider.embed_numpy([query])
        query_vector = vectors[0].tolist()
        query_filter = self._build_company_filter(company_ids)

        # Oversample to account for multi-passage parent chunks before deduplication.
        fetch_limit = max(top_k * 4, 24)
        response = self._client.query_points(
            collection_name=self.collection_name,
            query=query_vector,
            query_filter=query_filter,
            limit=fetch_limit,
            with_payload=True,
        )

        best_by_chunk: dict[str, tuple[float, DocumentChunk]] = {}
        for point in response.points:
            payload = point.payload or {}
            score = float(point.score)
            if score <= 0.0:
                continue
            parent_id = str(payload.get("parent_chunk_id") or payload["chunk_id"])
            existing = best_by_chunk.get(parent_id)
            if existing is None or score > existing[0]:
                chunk = self._chunk_from_payload(payload)
                best_by_chunk[parent_id] = (score, chunk)

        ranked = sorted(
            best_by_chunk.values(),
            key=lambda item: (-item[0], item[1].chunk_id),
        )[:top_k]

        return [
            ScoredChunk(chunk=chunk, score=score, rank=idx, source="semantic")
            for idx, (score, chunk) in enumerate(ranked, start=1)
        ]

    def retrieve(
        self,
        query: str,
        top_k: int = 8,
        company_ids: Optional[Sequence[CompanyId]] = None,
    ) -> list[DocumentChunk]:
        """Retrieve top-k relevant DocumentChunk records matching ``Retriever`` protocol."""
        return [
            item.chunk
            for item in self.retrieve_with_scores(
                query=query,
                top_k=top_k,
                company_ids=company_ids,
            )
        ]
