"""Debounced, bounded local folder watching with persistent retry status."""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import logging
import os
from pathlib import Path
from typing import Any

from sqlalchemy import select
from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

from app.config import Settings, split_list
from app.database.database import Database
from app.database.models import Document, WatchedFile, WatchFolder, utcnow
from app.database.repositories import DocumentRepository
from app.exceptions import ConflictError, InvalidInputError, NotFoundError, ServiceUnavailableError
from app.rag.document_parser import SUPPORTED_TYPES
from app.services.document_service import DocumentService
from app.services.knowledge_graph import KnowledgeGraphService
from app.services.notification_service import notify
from app.services.suggestion_service import SuggestionService

logger = logging.getLogger(__name__)
MAX_RETRIES = 3
MAX_QUEUE_SIZE = 200


class _EventHandler(FileSystemEventHandler):
    def __init__(self, service: WatchFolderService, watch_id: int, user_id: int) -> None:
        self.service = service
        self.watch_id = watch_id
        self.user_id = user_id

    def on_created(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            self.service.enqueue_from_thread(
                self.watch_id, self.user_id, Path(os.fsdecode(event.src_path))
            )

    def on_modified(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            self.service.enqueue_from_thread(
                self.watch_id, self.user_id, Path(os.fsdecode(event.src_path))
            )

    def on_moved(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            self.service.enqueue_from_thread(
                self.watch_id, self.user_id, Path(os.fsdecode(event.dest_path))
            )


class WatchFolderService:
    def __init__(
        self,
        db: Database,
        settings: Settings,
        documents: DocumentService,
        graph: KnowledgeGraphService,
        suggestions: SuggestionService | None = None,
    ) -> None:
        self.db = db
        self.settings = settings
        self.documents = documents
        self.graph = graph
        self.suggestions = suggestions
        self.observer = Observer()
        self.queue: asyncio.Queue[tuple[int, int, Path]] = asyncio.Queue(MAX_QUEUE_SIZE)
        self.loop: asyncio.AbstractEventLoop | None = None
        self.worker: asyncio.Task[None] | None = None
        self.handles: dict[int, Any] = {}
        self._queued: set[tuple[int, str]] = set()
        self.debounce_seconds = 0.3

    def _allowed_roots(self) -> list[Path]:
        roots: list[Path] = []
        for raw in split_list(self.settings.allowed_directories):
            path = Path(raw).expanduser().resolve()
            if path.is_dir():
                roots.append(path)
        return roots

    def validate_directory(self, raw: str) -> Path:
        if not self.settings.enable_watch_folders:
            raise ServiceUnavailableError("Watch folders are disabled in local settings.")
        candidate = Path(raw).expanduser()
        if candidate.is_symlink():
            raise InvalidInputError("Watched folders cannot be symbolic links.")
        try:
            path = candidate.resolve(strict=True)
        except OSError as exc:
            raise InvalidInputError("Choose an existing local folder.") from exc
        roots = self._allowed_roots()
        if not path.is_dir() or not any(
            path == root or path.is_relative_to(root) for root in roots
        ):
            raise InvalidInputError(
                "Choose a folder inside the administrator-approved directory list."
            )
        return path

    async def start(self) -> None:
        if not self.settings.enable_watch_folders or self.worker is not None:
            return
        self.loop = asyncio.get_running_loop()
        async with self.db.session_scope() as session:
            rows = list(
                (await session.scalars(select(WatchFolder).where(WatchFolder.enabled))).all()
            )
            retry_rows = list(
                (
                    await session.scalars(
                        select(WatchedFile, WatchFolder.user_id)
                        .join(WatchFolder)
                        .where(
                            WatchFolder.enabled,
                            WatchedFile.status.in_(["queued", "failed"]),
                            WatchedFile.attempts < MAX_RETRIES,
                        )
                    )
                ).all()
            )
        self.observer.start()
        self.worker = asyncio.create_task(self._work(), name="jarvis-watch-folder-worker")
        for row in rows:
            await self._schedule(row.id, row.user_id, Path(row.path))
        for watched, user_id in retry_rows:
            await self.enqueue(watched.watch_folder_id, user_id, Path(watched.path))

    async def stop(self) -> None:
        if self.worker is not None:
            self.worker.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self.worker
            self.worker = None
        if self.observer.is_alive():
            self.observer.stop()
            await asyncio.to_thread(self.observer.join, 5)

    async def _schedule(self, watch_id: int, user_id: int, path: Path) -> None:
        if not path.is_dir() or path.is_symlink():
            return
        handler = _EventHandler(self, watch_id, user_id)
        self.handles[watch_id] = self.observer.schedule(handler, str(path), recursive=True)
        for candidate in path.rglob("*"):
            if (
                candidate.is_file()
                and not candidate.is_symlink()
                and candidate.suffix.lower() in SUPPORTED_TYPES
            ):
                await self.enqueue(watch_id, user_id, candidate)

    def enqueue_from_thread(self, watch_id: int, user_id: int, path: Path) -> None:
        if self.loop is not None and not self.loop.is_closed():
            self.loop.call_soon_threadsafe(
                lambda: asyncio.create_task(self.enqueue(watch_id, user_id, path))
            )

    async def enqueue(self, watch_id: int, user_id: int, path: Path) -> None:
        key = (watch_id, str(path))
        if key in self._queued:
            return
        async with self.db.session_scope() as session:
            watch = await session.scalar(
                select(WatchFolder).where(
                    WatchFolder.id == watch_id, WatchFolder.user_id == user_id, WatchFolder.enabled
                )
            )
            if watch is None:
                return
            root = Path(watch.path).resolve()
            if path.is_symlink() or path.suffix.lower() not in SUPPORTED_TYPES:
                return
            try:
                resolved = path.resolve(strict=True)
            except OSError:
                return
            if not resolved.is_file() or not resolved.is_relative_to(root):
                return
            relative = str(resolved.relative_to(root))
            row = await session.scalar(
                select(WatchedFile).where(
                    WatchedFile.watch_folder_id == watch_id, WatchedFile.path == relative
                )
            )
            if row is None:
                row = WatchedFile(
                    watch_folder_id=watch_id, path=relative, status="queued", attempts=0
                )
                session.add(row)
            elif row.status == "indexed":
                current_hash = hashlib.sha256(resolved.read_bytes()).hexdigest()
                if row.content_hash == current_hash:
                    return
                row.status, row.attempts, row.last_error = "queued", 0, None
            else:
                row.status = "queued"
                row.last_error = None
            await session.commit()
        self._queued.add(key)
        await self.queue.put((watch_id, user_id, resolved))

    async def add(self, user_id: int, raw_path: str) -> WatchFolder:
        path = self.validate_directory(raw_path)
        async with self.db.session_scope() as session:
            existing = await session.scalar(
                select(WatchFolder).where(
                    WatchFolder.user_id == user_id, WatchFolder.path == str(path)
                )
            )
            if existing:
                existing.enabled = True
                await session.commit()
                row = existing
            else:
                row = WatchFolder(user_id=user_id, path=str(path), enabled=True)
                session.add(row)
                await session.commit()
                await session.refresh(row)
        if self.worker is None:
            await self.start()
        else:
            await self._schedule(row.id, user_id, path)
        return row

    async def remove(self, user_id: int, watch_id: int) -> None:
        async with self.db.session_scope() as session:
            row = await session.scalar(
                select(WatchFolder).where(
                    WatchFolder.id == watch_id, WatchFolder.user_id == user_id
                )
            )
            if row is None:
                raise NotFoundError("Watched folder not found.")
            await session.delete(row)
            await session.commit()
        handle = self.handles.pop(watch_id, None)
        if handle is not None and self.observer.is_alive():
            self.observer.unschedule(handle)

    async def list_for_user(self, user_id: int) -> list[dict[str, Any]]:
        async with self.db.session_scope() as session:
            rows = await session.scalars(
                select(WatchFolder)
                .where(WatchFolder.user_id == user_id)
                .order_by(WatchFolder.created_at.desc())
            )
            result = []
            for folder in rows:
                files = await session.scalars(
                    select(WatchedFile)
                    .where(WatchedFile.watch_folder_id == folder.id)
                    .order_by(WatchedFile.updated_at.desc())
                    .limit(20)
                )
                result.append(
                    {
                        "id": folder.id,
                        "path": folder.path,
                        "enabled": folder.enabled,
                        "files": [
                            {
                                "path": item.path,
                                "status": item.status,
                                "attempts": item.attempts,
                                "error": item.last_error,
                            }
                            for item in files
                        ],
                    }
                )
            return result

    async def retry_failed(self, user_id: int, watch_id: int) -> int:
        async with self.db.session_scope() as session:
            rows = await session.execute(
                select(WatchedFile, WatchFolder.path)
                .join(WatchFolder)
                .where(
                    WatchFolder.id == watch_id,
                    WatchFolder.user_id == user_id,
                    WatchedFile.watch_folder_id == watch_id,
                    WatchedFile.status == "failed",
                )
            )
            pairs = list(rows)
            files = [(row.path, Path(folder) / row.path) for row, folder in pairs]
            for row, _ in pairs:
                row.attempts = 0
                row.status = "queued"
            await session.commit()
        for _relative, full_path in files:
            await self.enqueue(watch_id, user_id, full_path)
        return len(files)

    async def _work(self) -> None:
        while True:
            watch_id, user_id, path = await self.queue.get()
            key = (watch_id, str(path))
            try:
                await asyncio.sleep(self.debounce_seconds)
                await self._process(watch_id, user_id, path)
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Watched file processing failed")
            finally:
                self._queued.discard(key)
                self.queue.task_done()

    async def _process(self, watch_id: int, user_id: int, path: Path) -> None:
        async with self.db.session_scope() as session:
            watch = await session.scalar(
                select(WatchFolder).where(
                    WatchFolder.id == watch_id, WatchFolder.user_id == user_id, WatchFolder.enabled
                )
            )
            if watch is None:
                return
            root = Path(watch.path).resolve()
        if path.is_symlink() or not path.resolve().is_relative_to(root):
            await self._fail(
                watch_id, path, "File is outside the watched folder or is a symbolic link."
            )
            return
        stable = await self._wait_until_stable(path)
        if not stable:
            await self._fail(watch_id, path, "File did not finish copying before the retry limit.")
            return
        try:
            size = path.stat().st_size
        except OSError:
            await self._fail(watch_id, path, "File became unavailable before indexing.")
            return
        if size > self.settings.max_upload_mb * 1024 * 1024:
            await self._fail(watch_id, path, "File exceeds the configured upload size limit.")
            return
        content = await asyncio.to_thread(path.read_bytes)
        content_hash = hashlib.sha256(content).hexdigest()
        document: Document | None
        try:
            document = await self.documents.ingest(user_id, path.name, content)
        except ConflictError:
            async with self.db.session_scope() as session:
                document = await DocumentRepository(session).get_by_hash(user_id, content_hash)
            if document is None:
                await self._fail(watch_id, path, "Duplicate document state could not be found.")
                return
        except Exception as exc:
            await self._fail(watch_id, path, getattr(exc, "message", "Indexing failed."))
            return
        if document is None:
            await self._fail(watch_id, path, "Document indexing returned no document.")
            return
        async with self.db.session_scope() as session:
            relative = str(path.resolve().relative_to(root))
            row = await session.scalar(
                select(WatchedFile).where(
                    WatchedFile.watch_folder_id == watch_id, WatchedFile.path == relative
                )
            )
            old_document_id = row.document_id if row is not None else None
        if old_document_id is not None and old_document_id != document.id:
            await self.documents.delete(user_id, old_document_id)
            await self.graph.remove_document(user_id, old_document_id)
        async with self.db.session_scope() as session:
            row = await session.scalar(
                select(WatchedFile).where(
                    WatchedFile.watch_folder_id == watch_id, WatchedFile.path == relative
                )
            )
            if row is not None:
                row.status, row.document_id, row.content_hash = "indexed", document.id, content_hash
                row.attempts, row.last_error, row.updated_at = 0, None, utcnow()
            await session.commit()
        await asyncio.to_thread(notify, "JARVIS knowledge updated", f"Indexed {path.name}.")
        if self.suggestions is not None:
            await self.suggestions.emit(
                user_id,
                "indexing_finished",
                f"indexed:{document.id}",
                "Document indexed",
                f"JARVIS indexed {path.name} locally.",
            )

    async def _wait_until_stable(self, path: Path) -> bool:
        previous: tuple[int, int] | None = None
        stable_count = 0
        for _ in range(8):
            await asyncio.sleep(0.2)
            try:
                stat = path.stat()
            except OSError:
                return False
            current = (stat.st_size, stat.st_mtime_ns)
            if current == previous:
                stable_count += 1
                if stable_count >= 2:
                    return True
            else:
                stable_count = 0
            previous = current
        return False

    async def _fail(self, watch_id: int, path: Path, error: str) -> None:
        async with self.db.session_scope() as session:
            watch = await session.scalar(select(WatchFolder).where(WatchFolder.id == watch_id))
            if watch is None:
                return
            root = Path(watch.path).resolve()
            try:
                relative = str(path.resolve(strict=False).relative_to(root))
            except ValueError:
                relative = path.name
            row = await session.scalar(
                select(WatchedFile).where(
                    WatchedFile.watch_folder_id == watch_id, WatchedFile.path == relative
                )
            )
            if row is None:
                row = WatchedFile(watch_folder_id=watch_id, path=relative, attempts=0)
                session.add(row)
            row.attempts += 1
            row.last_error = error[:400]
            row.status = "queued" if row.attempts < MAX_RETRIES else "failed"
            await session.commit()
            retry = row.attempts < MAX_RETRIES
            user_id = watch.user_id
        if retry:
            asyncio.create_task(self._retry_later(watch_id, user_id, path, row.attempts))
        else:
            await asyncio.to_thread(
                notify, "JARVIS indexing needs attention", f"{path.name}: {error[:120]}"
            )

    async def _retry_later(self, watch_id: int, user_id: int, path: Path, attempts: int) -> None:
        await asyncio.sleep(min(2**attempts * 0.2, 2))
        await self.enqueue(watch_id, user_id, path)
