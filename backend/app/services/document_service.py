"""Validate, parse, embed and persist a user's private documents locally."""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
import uuid
from pathlib import Path, PurePosixPath
from typing import Any

from sqlalchemy.exc import IntegrityError

from app.config import Settings
from app.database.database import Database
from app.database.models import Document
from app.database.repositories import DocumentRepository
from app.exceptions import ConflictError, InvalidInputError, NotFoundError
from app.rag.document_parser import SUPPORTED_TYPES, DocumentParser, TextSection
from app.rag.embeddings import LocalEmbeddings
from app.rag.vector_store import DocumentVectorStore

MAX_EXTRACTED_CHARACTERS = 2_000_000
MAX_DOCUMENT_CHUNKS = 5_000


class DocumentService:
    def __init__(
        self,
        db: Database,
        settings: Settings,
        *,
        parser: DocumentParser | None = None,
        embeddings: Any | None = None,
        vectors: Any | None = None,
    ) -> None:
        self.db = db
        self.settings = settings
        self.parser = parser or DocumentParser()
        self._embeddings = embeddings
        self._vectors = vectors

    @property
    def embeddings(self) -> Any:
        if self._embeddings is None:
            self._embeddings = LocalEmbeddings(
                self.settings.embedding_model,
                self.settings.resolve_path(self.settings.embedding_cache_directory),
            )
        return self._embeddings

    @property
    def vectors(self) -> Any:
        if self._vectors is None:
            self._vectors = DocumentVectorStore(
                self.settings.resolve_path(self.settings.chroma_persist_directory)
            )
        return self._vectors

    async def ingest(
        self,
        user_id: int,
        filename: str,
        content: bytes,
        *,
        source_metadata: dict[str, Any] | None = None,
    ) -> Document:
        safe_name = self._safe_filename(filename)
        extension = Path(safe_name).suffix.lower()
        content_type = SUPPORTED_TYPES.get(extension)
        if content_type is None:
            raise InvalidInputError("Supported files are PDF, DOCX, TXT and Markdown.")
        if not content:
            raise InvalidInputError("The uploaded document is empty.")
        if len(content) > self.settings.max_upload_mb * 1024 * 1024:
            raise InvalidInputError(
                f"Documents must be no larger than {self.settings.max_upload_mb} MB."
            )
        content_hash = hashlib.sha256(content).hexdigest()
        async with self.db.session_scope() as session:
            if await DocumentRepository(session).get_by_hash(user_id, content_hash):
                raise ConflictError("This document is already in your knowledge base.")

        sections, page_count = await asyncio.to_thread(self.parser.parse, content, extension)
        if sum(len(section.text) for section in sections) > MAX_EXTRACTED_CHARACTERS:
            raise InvalidInputError(
                "Extracted document text exceeds the 2 million character indexing limit."
            )
        chunks, metadata = self._chunk(sections, source_metadata)
        if not chunks:
            raise InvalidInputError("No readable text was found in the document.")
        if len(chunks) > MAX_DOCUMENT_CHUNKS:
            raise InvalidInputError("The document produces too many chunks to index at once.")
        vectors = await asyncio.to_thread(self.embeddings.encode, chunks)
        if len(vectors) != len(chunks):
            raise RuntimeError("The local embedding model returned an incomplete batch.")

        root = self.settings.resolve_path(self.settings.document_directory).resolve()
        file_path = root / str(user_id) / f"{uuid.uuid4().hex}{extension}"
        vector_store = self.vectors
        file_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            file_path.write_bytes(content)
        except OSError:
            file_path.unlink(missing_ok=True)
            raise
        document: Document | None = None
        try:
            async with self.db.session_scope() as session:
                document = await DocumentRepository(session).create(
                    user_id=user_id,
                    filename=safe_name,
                    content_type=content_type,
                    content_hash=content_hash,
                    file_path=str(file_path),
                    status="indexed",
                    page_count=page_count,
                    chunk_count=len(chunks),
                    metadata_json=json.dumps(source_metadata, ensure_ascii=False, default=str)
                    if source_metadata
                    else None,
                )
                await session.commit()
            await asyncio.to_thread(
                vector_store.add,
                user_id=user_id,
                document_id=document.id,
                chunks=chunks,
                embeddings=vectors,
                metadatas=metadata,
            )
        except IntegrityError as exc:
            file_path.unlink(missing_ok=True)
            raise ConflictError("This document is already in your knowledge base.") from exc
        except BaseException:
            if document is not None:
                try:
                    await asyncio.to_thread(
                        vector_store.delete_document, user_id=user_id, document_id=document.id
                    )
                    async with self.db.session_scope() as session:
                        stored = await DocumentRepository(session).get(user_id, document.id)
                        if stored is not None:
                            await DocumentRepository(session).delete(stored)
                    file_path.unlink(missing_ok=True)
                except Exception:
                    # Keep the file and row for recovery if compensation also fails.
                    raise
            else:
                file_path.unlink(missing_ok=True)
            raise
        return document

    async def list_documents(self, user_id: int) -> list[Document]:
        async with self.db.session_scope() as session:
            return await DocumentRepository(session).list(user_id)

    async def retrieve(self, user_id: int, query: str, limit: int = 5) -> list[dict[str, Any]]:
        """Blend local vector similarity with lexical overlap and attach owned source names."""
        query_terms = set(re.findall(r"[\w]{2,}", query.casefold()))
        if not query_terms:
            return []
        vector = await asyncio.to_thread(self.embeddings.encode, [query])
        hits = await asyncio.to_thread(
            self.vectors.search, user_id=user_id, query=query, embedding=vector[0], limit=30
        )
        ranked: list[tuple[float, dict[str, Any]]] = []
        for hit in hits:
            terms = set(re.findall(r"[\w]{2,}", hit["text"].casefold()))
            lexical = len(query_terms & terms) / len(query_terms)
            semantic = 1.0 / (1.0 + max(0.0, float(hit["distance"])))
            ranked.append((0.65 * semantic + 0.35 * lexical, hit))
        ranked.sort(key=lambda item: item[0], reverse=True)
        result: list[dict[str, Any]] = []
        async with self.db.session_scope() as session:
            repository = DocumentRepository(session)
            for score, hit in ranked[:limit]:
                metadata = hit["metadata"]
                document_id = int(metadata["document_id"])
                document = await repository.get(user_id, document_id)
                if document is None:
                    continue
                result.append(
                    {
                        "document_id": document_id,
                        "filename": document.filename,
                        "page": metadata.get("page"),
                        "heading": metadata.get("heading") or None,
                        "score": round(score, 3),
                        "text": hit["text"],
                    }
                )
        return result

    async def index_memory(self, user_id: int, memory_id: int, text: str) -> None:
        encoded = await asyncio.to_thread(self.embeddings.encode, [text])
        await asyncio.to_thread(
            self.vectors.add_memory,
            user_id=user_id,
            memory_id=memory_id,
            text=text,
            embedding=encoded[0],
        )

    async def forget_memory(self, user_id: int, memory_id: int) -> None:
        await asyncio.to_thread(self.vectors.delete_memory, user_id=user_id, memory_id=memory_id)

    async def clear_memories(self, user_id: int) -> None:
        await asyncio.to_thread(self.vectors.delete_user_memories, user_id=user_id)

    async def retrieve_memories(self, user_id: int, query: str, limit: int = 5) -> list[str]:
        encoded = await asyncio.to_thread(self.embeddings.encode, [query])
        hits = await asyncio.to_thread(
            self.vectors.search_memories,
            user_id=user_id,
            embedding=encoded[0],
            limit=max(limit * 4, 20),
        )
        query_terms = set(re.findall(r"[\w]{2,}", query.casefold()))
        ranked: list[tuple[float, str]] = []
        for hit in hits:
            text = hit["text"]
            memory_terms = set(re.findall(r"[\w]{2,}", text.casefold()))
            lexical = len(query_terms & memory_terms) / len(query_terms) if query_terms else 0.0
            semantic = 1.0 / (1.0 + max(0.0, float(hit["distance"])))
            ranked.append((0.45 * semantic + 0.55 * lexical, text))
        ranked.sort(key=lambda item: item[0], reverse=True)
        return [text for score, text in ranked[:limit] if score >= 0.35]

    async def delete(self, user_id: int, document_id: int) -> None:
        async with self.db.session_scope() as session:
            document = await DocumentRepository(session).get(user_id, document_id)
        if document is None:
            raise NotFoundError("Document not found.")
        path = Path(document.file_path).resolve()
        root = self.settings.resolve_path(self.settings.document_directory).resolve()
        if not path.is_relative_to(root):
            raise RuntimeError("Stored document path is outside the private document directory.")
        # Remove vectors first so a failed vector-store operation leaves the file and row intact.
        await asyncio.to_thread(
            self.vectors.delete_document, user_id=user_id, document_id=document_id
        )
        async with self.db.session_scope() as session:
            current = await DocumentRepository(session).get(user_id, document_id)
            if current is None:
                return
            await DocumentRepository(session).delete(current)
        path.unlink(missing_ok=True)

    @staticmethod
    def _safe_filename(filename: str) -> str:
        leaf = PurePosixPath(filename.replace("\\", "/")).name
        cleaned = re.sub(r"[\x00-\x1f\x7f]", "", leaf).strip().strip(".")
        if not cleaned or len(cleaned) > 255:
            raise InvalidInputError("Give the document a valid filename of at most 255 characters.")
        return cleaned

    @staticmethod
    def _chunk(
        sections: list[TextSection], source_metadata: dict[str, Any] | None = None
    ) -> tuple[list[str], list[dict[str, Any]]]:
        from langchain_text_splitters import RecursiveCharacterTextSplitter

        splitter = RecursiveCharacterTextSplitter(
            chunk_size=900,
            chunk_overlap=120,
            add_start_index=True,
            separators=["\n\n", "\n", ". ", " ", ""],
        )
        chunks: list[str] = []
        metadata: list[dict[str, Any]] = []
        for section in sections:
            pieces = splitter.split_text(section.text)
            for piece in pieces:
                chunks.append(f"{section.heading}\n{piece}" if section.heading else piece)
                item: dict[str, Any] = {"heading": section.heading or "", **(source_metadata or {})}
                if section.page is not None:
                    item["page"] = section.page
                metadata.append(item)
        return chunks, metadata
