import io
from pathlib import Path
from types import SimpleNamespace

import pytest
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from app.config import Settings
from app.database.repositories import DocumentRepository, UserRepository
from app.exceptions import ConflictError, InvalidInputError, NotFoundError
from app.rag.document_parser import DocumentParser, TextSection
from app.services.document_service import DocumentService


class FakeEmbeddings:
    def encode(self, texts: list[str]) -> list[list[float]]:
        return [[float(index), 1.0] for index, _ in enumerate(texts)]


class FakeVectors:
    def __init__(self) -> None:
        self.documents: dict[tuple[int, int], list[str]] = {}
        self.deleted: list[tuple[int, int]] = []

    def add(self, **values) -> None:
        self.documents[(values["user_id"], values["document_id"])] = values["chunks"]

    def delete_document(self, *, user_id: int, document_id: int) -> None:
        self.deleted.append((user_id, document_id))
        self.documents.pop((user_id, document_id), None)


class FakeParser:
    def parse(self, content: bytes, extension: str) -> tuple[list[TextSection], int]:
        assert extension == ".md"
        return [TextSection(content.decode(), 1, "Notes")], 1


async def test_ingest_is_private_deduplicated_and_deletes_every_store(
    db, migrated_settings: Settings, tmp_path: Path
) -> None:
    async with db.session_scope() as session:
        user = await UserRepository(session).create("ada", "test-hash")
        user_id = user.id
    settings = migrated_settings.model_copy(
        update={"document_directory": str(tmp_path / "documents"), "max_upload_mb": 1}
    )
    vectors = FakeVectors()
    service = DocumentService(
        db, settings, parser=FakeParser(), embeddings=FakeEmbeddings(), vectors=vectors
    )
    row = await service.ingest(user_id, "..\\private notes.md", b"Private project notes")
    file_path = Path(row.file_path)
    assert row.filename == "private notes.md"
    assert file_path.is_file()
    assert row.page_count == 1 and row.chunk_count == 1
    assert vectors.documents[(user_id, row.id)] == ["Notes\nPrivate project notes"]
    assert [item.id for item in await service.list_documents(user_id)] == [row.id]
    with pytest.raises(ConflictError, match="already"):
        await service.ingest(user_id, "again.md", b"Private project notes")
    with pytest.raises(NotFoundError):
        await service.delete(user_id + 1, row.id)

    await service.delete(user_id, row.id)
    assert not file_path.exists()
    assert (user_id, row.id) in vectors.deleted
    assert not vectors.documents
    async with db.session_scope() as session:
        assert await DocumentRepository(session).get(user_id, row.id) is None


async def test_ingest_rejects_unsupported_or_oversized_files(
    db, migrated_settings, tmp_path
) -> None:
    settings = migrated_settings.model_copy(
        update={"document_directory": str(tmp_path / "documents"), "max_upload_mb": 1}
    )
    service = DocumentService(db, settings, embeddings=FakeEmbeddings(), vectors=FakeVectors())
    with pytest.raises(InvalidInputError, match="Supported files"):
        await service.ingest(1, "payload.exe", b"x")
    with pytest.raises(InvalidInputError, match="no larger"):
        await service.ingest(1, "large.txt", b"x" * (1024 * 1024 + 1))


async def test_failed_vector_add_rolls_back_metadata_and_source_file(
    db, migrated_settings: Settings, tmp_path: Path
) -> None:
    async with db.session_scope() as session:
        user = await UserRepository(session).create("vectorfail", "test-hash")
        user_id = user.id
    settings = migrated_settings.model_copy(
        update={"document_directory": str(tmp_path / "documents")}
    )

    class BrokenVectors(FakeVectors):
        def add(self, **_values) -> None:
            raise RuntimeError("simulated vector write failure")

    vectors = BrokenVectors()
    service = DocumentService(
        db, settings, parser=FakeParser(), embeddings=FakeEmbeddings(), vectors=vectors
    )
    with pytest.raises(RuntimeError, match="simulated"):
        await service.ingest(user_id, "notes.md", b"Private project notes")
    assert await service.list_documents(user_id) == []
    assert list((tmp_path / "documents").rglob("*.md")) == []
    assert vectors.deleted == [(user_id, 1)]


def test_parser_cleans_text_and_rejects_binary_plain_text() -> None:
    parser = DocumentParser()
    sections, pages = parser.parse(b"# Heading\r\n\r\n  A   useful note.", ".md")
    assert pages == 1
    assert sections == [TextSection("# Heading\nA useful note.", 1, "Heading")]
    with pytest.raises(InvalidInputError, match="plain text"):
        parser.parse(b"a\x00b", ".txt")


def test_parser_extracts_docx_heading_and_paragraph() -> None:
    from docx import Document as WordDocument

    package = WordDocument()
    package.add_heading("Project", level=1)
    package.add_paragraph("The project is local and private.")
    stream = io.BytesIO()
    package.save(stream)
    sections, pages = DocumentParser().parse(stream.getvalue(), ".docx")
    assert pages == 0
    assert sections == [TextSection("The project is local and private.", None, "Project")]


def test_parser_extracts_pdf_text_with_page_metadata() -> None:
    writer = PdfWriter()
    page = writer.add_blank_page(width=300, height=300)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
    )
    content = DecodedStreamObject()
    content.set_data(b"BT /F1 12 Tf 50 250 Td (Page hello) Tj ET")
    page[NameObject("/Contents")] = content
    stream = io.BytesIO()
    writer.write(stream)
    sections, pages = DocumentParser().parse(stream.getvalue(), ".pdf")
    assert pages == 1
    assert sections == [TextSection("Page hello", 1, None)]


def test_parser_uses_local_ocr_for_a_scanned_pdf(monkeypatch) -> None:
    import sys
    from types import SimpleNamespace

    class Bitmap:
        def to_pil(self):
            return SimpleNamespace(close=lambda: None)

        def close(self) -> None:
            pass

    class Page:
        def render(self, *, scale: int) -> Bitmap:
            assert scale == 2
            return Bitmap()

        def close(self) -> None:
            pass

    class PdfiumDocument:
        def __getitem__(self, _index: int) -> Page:
            return Page()

        def close(self) -> None:
            pass

    class EmptyPage:
        def extract_text(self) -> str:
            return ""

    monkeypatch.setitem(
        sys.modules,
        "pypdf",
        SimpleNamespace(
            PdfReader=lambda *_args, **_kwargs: SimpleNamespace(
                is_encrypted=False, pages=[EmptyPage()]
            )
        ),
    )
    monkeypatch.setitem(
        sys.modules, "pypdfium2", SimpleNamespace(PdfDocument=lambda _: PdfiumDocument())
    )
    monkeypatch.setitem(
        sys.modules,
        "pytesseract",
        SimpleNamespace(
            image_to_string=lambda _image, timeout: "Scanned page text",
            TesseractNotFoundError=RuntimeError,
        ),
    )
    sections, pages = DocumentParser().parse(b"scanned pdf bytes", ".pdf")
    assert pages == 1
    assert sections == [TextSection("Scanned page text", 1, None)]


def test_vector_store_keeps_user_and_document_ids_in_metadata(monkeypatch, tmp_path) -> None:
    from app.rag.vector_store import DocumentVectorStore

    calls = []

    class Collection:
        def add(self, **kwargs) -> None:
            calls.append(("add", kwargs))

        def delete(self, **kwargs) -> None:
            calls.append(("delete", kwargs))

    collection = Collection()
    fake = SimpleNamespace(
        PersistentClient=lambda **_: SimpleNamespace(
            get_or_create_collection=lambda *_, **__: collection
        ),
        config=SimpleNamespace(Settings=lambda **kwargs: kwargs),
    )
    monkeypatch.setitem(__import__("sys").modules, "chromadb", fake)
    monkeypatch.setitem(
        __import__("sys").modules,
        "chromadb.config",
        SimpleNamespace(Settings=lambda **kwargs: kwargs),
    )
    store = DocumentVectorStore(tmp_path)
    store.add(
        user_id=7,
        document_id=4,
        chunks=["private chunk"],
        embeddings=[[0.1, 0.2]],
        metadatas=[{"page": 2}],
    )
    store.delete_document(user_id=7, document_id=4)
    assert calls[0][1]["metadatas"][0]["user_id"] == "7"
    assert calls[0][1]["ids"] == ["u7-d4-c0"]
    assert calls[1][1]["where"]["$and"] == [{"user_id": "7"}, {"document_id": "4"}]


def test_persistent_chroma_store_add_and_delete_round_trip(tmp_path: Path) -> None:
    from app.rag.vector_store import DocumentVectorStore

    store = DocumentVectorStore(tmp_path / "vectors")
    store.add(
        user_id=3,
        document_id=8,
        chunks=["A local test chunk"],
        embeddings=[[0.2, 0.8]],
        metadatas=[{"page": 1, "heading": "Test"}],
    )
    found = store._collection.get(where={"user_id": "3"}, include=["documents", "metadatas"])
    assert found["documents"] == ["A local test chunk"]
    assert found["metadatas"][0]["page"] == 1
    store.delete_document(user_id=3, document_id=8)
    assert store._collection.count() == 0
