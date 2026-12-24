"""Persistent Chroma collection for local document chunk vectors."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any, cast

from app.exceptions import ServiceUnavailableError


class DocumentVectorStore:
    def __init__(self, path: Path) -> None:
        try:
            import chromadb
            from chromadb.config import Settings as ChromaSettings
        except ImportError as exc:
            raise ServiceUnavailableError(
                "Install chromadb to enable the local document index."
            ) from exc
        self._lock = threading.RLock()
        self._client = chromadb.PersistentClient(
            path=str(path), settings=ChromaSettings(anonymized_telemetry=False)
        )
        self._collection = self._client.get_or_create_collection(
            "jarvis_documents", metadata={"hnsw:space": "cosine"}
        )

    def add(
        self,
        *,
        user_id: int,
        document_id: int,
        chunks: list[str],
        embeddings: list[list[float]],
        metadatas: list[dict[str, Any]],
    ) -> None:
        if not chunks:
            return
        ids = [f"u{user_id}-d{document_id}-c{index}" for index in range(len(chunks))]
        values = [
            {**metadata, "user_id": str(user_id), "document_id": str(document_id)}
            for metadata in metadatas
        ]
        with self._lock:
            self._collection.add(
                ids=ids,
                documents=chunks,
                embeddings=cast(Any, embeddings),
                metadatas=cast(Any, values),
            )

    def delete_document(self, *, user_id: int, document_id: int) -> None:
        with self._lock:
            self._collection.delete(
                where={
                    "$and": [
                        {"user_id": str(user_id)},
                        {"document_id": str(document_id)},
                    ]
                }
            )
