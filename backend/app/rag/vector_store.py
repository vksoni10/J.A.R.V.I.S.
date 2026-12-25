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
        self._memory_collection = self._client.get_or_create_collection(
            "jarvis_memories", metadata={"hnsw:space": "cosine"}
        )

    def add_memory(
        self, *, user_id: int, memory_id: int, text: str, embedding: list[float]
    ) -> None:
        with self._lock:
            self._memory_collection.upsert(
                ids=[f"u{user_id}-m{memory_id}"],
                documents=[text],
                embeddings=cast(Any, [embedding]),
                metadatas=[{"user_id": str(user_id), "memory_id": str(memory_id)}],
            )

    def delete_memory(self, *, user_id: int, memory_id: int) -> None:
        with self._lock:
            self._memory_collection.delete(ids=[f"u{user_id}-m{memory_id}"])

    def delete_user_memories(self, *, user_id: int) -> None:
        with self._lock:
            self._memory_collection.delete(where={"user_id": str(user_id)})

    def delete_user_data(self, *, user_id: int) -> None:
        """Remove all Chroma entries for one account from both local collections."""
        with self._lock:
            self._collection.delete(where={"user_id": str(user_id)})
            self._memory_collection.delete(where={"user_id": str(user_id)})

    def count_user_data(self, *, user_id: int) -> int:
        """Count remaining account-owned entries without reading their text or embeddings."""
        with self._lock:
            docs = self._collection.get(where={"user_id": str(user_id)}, include=["metadatas"])
            memories = self._memory_collection.get(
                where={"user_id": str(user_id)}, include=["metadatas"]
            )
        return len(docs.get("ids") or []) + len(memories.get("ids") or [])

    def search_memories(
        self, *, user_id: int, embedding: list[float], limit: int = 5
    ) -> list[dict[str, Any]]:
        with self._lock:
            result = self._memory_collection.query(
                query_embeddings=cast(Any, [embedding]),
                n_results=limit,
                where={"user_id": str(user_id)},
                include=["documents", "metadatas", "distances"],
            )
        documents = (result.get("documents") or [[]])[0]
        metadatas = (result.get("metadatas") or [[]])[0]
        distances = (result.get("distances") or [[]])[0]
        return [
            {"text": text, "metadata": metadata or {}, "distance": distance}
            for text, metadata, distance in zip(documents, metadatas, distances, strict=True)
            if text
        ]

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

    def search(
        self, *, user_id: int, query: str, embedding: list[float], limit: int = 8
    ) -> list[dict[str, Any]]:
        """Return user-scoped vector candidates with their source metadata."""
        with self._lock:
            result = self._collection.query(
                query_embeddings=cast(Any, [embedding]),
                n_results=limit,
                where={"user_id": str(user_id)},
                include=["documents", "metadatas", "distances"],
            )
        documents = (result.get("documents") or [[]])[0]
        metadatas = (result.get("metadatas") or [[]])[0]
        distances = (result.get("distances") or [[]])[0]
        return [
            {"text": text, "metadata": metadata or {}, "distance": distance}
            for text, metadata, distance in zip(documents, metadatas, distances, strict=True)
            if text
        ]
