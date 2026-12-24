"""Extract clean, page-aware text from the file types accepted by document ingestion."""

from __future__ import annotations

import io
import re
import unicodedata
import zipfile
from dataclasses import dataclass

from app.exceptions import InvalidInputError, ServiceUnavailableError

SUPPORTED_TYPES = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".txt": "text/plain",
    ".md": "text/markdown",
}
MAX_DOCUMENT_PAGES = 500


@dataclass(frozen=True)
class TextSection:
    text: str
    page: int | None
    heading: str | None = None


def clean_text(value: str) -> str:
    """Normalize extracted text while retaining paragraph and heading boundaries."""
    value = unicodedata.normalize("NFKC", value).replace("\x00", "")
    value = re.sub(r"[\t\f\v ]+", " ", value)
    value = re.sub(r" *\n *", "\n", value)
    value = re.sub(r"\n{3,}", "\n\n", value)
    return value.strip()


class DocumentParser:
    """Parse PDFs, Word documents and plain text without executing document content."""

    def parse(self, content: bytes, extension: str) -> tuple[list[TextSection], int]:
        if not content:
            raise InvalidInputError("The uploaded document is empty.")
        if extension == ".pdf":
            return self._pdf(content)
        if extension == ".docx":
            return self._docx(content)
        if extension in {".txt", ".md"}:
            try:
                text = content.decode("utf-8-sig")
            except UnicodeDecodeError:
                try:
                    text = content.decode("cp1252")
                except UnicodeDecodeError as exc:
                    raise InvalidInputError(
                        "Text files must use UTF-8 or Windows-1252 encoding."
                    ) from exc
            if "\x00" in text:
                raise InvalidInputError("The uploaded file is not valid plain text.")
            return self._sections(clean_text(text), 1), 1
        raise InvalidInputError("Supported files are PDF, DOCX, TXT and Markdown.")

    def _pdf(self, content: bytes) -> tuple[list[TextSection], int]:
        try:
            from pypdf import PdfReader

            reader = PdfReader(io.BytesIO(content), strict=True)
            if reader.is_encrypted:
                raise InvalidInputError("Password-protected PDFs are not supported.")
            if len(reader.pages) > MAX_DOCUMENT_PAGES:
                raise InvalidInputError(f"PDFs may contain at most {MAX_DOCUMENT_PAGES} pages.")
            pages = [clean_text(page.extract_text() or "") for page in reader.pages]
        except InvalidInputError:
            raise
        except Exception as exc:
            raise InvalidInputError(
                "The PDF could not be read. Check that it is a valid PDF."
            ) from exc

        scanned = [index for index, text in enumerate(pages) if not text]
        if scanned:
            self._ocr_pages(content, pages, scanned)
        sections = [
            section
            for page_no, text in enumerate(pages, start=1)
            for section in self._sections(text, page_no)
        ]
        if not sections:
            raise InvalidInputError("No readable text was found in the PDF.")
        return sections, len(pages)

    @staticmethod
    def _ocr_pages(content: bytes, pages: list[str], indexes: list[int]) -> None:
        try:
            import pypdfium2 as pdfium
            import pytesseract
        except ImportError as exc:
            raise ServiceUnavailableError(
                "Install pypdfium2 and pytesseract to OCR scanned PDFs."
            ) from exc
        try:
            document = pdfium.PdfDocument(content)
            try:
                for index in indexes:
                    page = document[index]
                    bitmap = page.render(scale=2)
                    image = bitmap.to_pil()
                    try:
                        pages[index] = clean_text(pytesseract.image_to_string(image, timeout=30))
                    finally:
                        image.close()
                        bitmap.close()
                        page.close()
            finally:
                document.close()
        except pytesseract.TesseractNotFoundError as exc:
            raise ServiceUnavailableError(
                "Scanned PDF OCR needs the free Tesseract executable installed and available on PATH."
            ) from exc
        except Exception as exc:
            raise ServiceUnavailableError("OCR could not process a scanned PDF page.") from exc

    @staticmethod
    def _docx(content: bytes) -> tuple[list[TextSection], int]:
        try:
            from docx import Document as WordDocument

            with zipfile.ZipFile(io.BytesIO(content)) as package:
                if sum(item.file_size for item in package.infolist()) > 100 * 1024 * 1024:
                    raise InvalidInputError("The expanded Word document is too large to parse.")
            document = WordDocument(io.BytesIO(content))
        except InvalidInputError:
            raise
        except Exception as exc:
            raise InvalidInputError("The Word document could not be read.") from exc
        sections: list[TextSection] = []
        heading: str | None = None
        paragraphs: list[str] = []
        for paragraph in document.paragraphs:
            text = clean_text(paragraph.text)
            if not text:
                continue
            if paragraph.style is not None and paragraph.style.name.startswith("Heading"):
                if paragraphs:
                    sections.append(TextSection("\n".join(paragraphs), None, heading))
                    paragraphs = []
                heading = text
            else:
                paragraphs.append(text)
        for table in document.tables:
            paragraphs.extend(
                " | ".join(clean_text(cell.text) for cell in row.cells) for row in table.rows
            )
        if paragraphs:
            sections.append(TextSection("\n".join(paragraphs), None, heading))
        if not sections:
            raise InvalidInputError("No readable text was found in the Word document.")
        return sections, 0

    @staticmethod
    def _sections(text: str, page: int) -> list[TextSection]:
        if not text:
            return []
        sections: list[TextSection] = []
        current_heading: str | None = None
        body: list[str] = []
        for line in text.splitlines():
            match = re.match(r"^#{1,6}\s+(.+?)\s*#*$", line.strip())
            if match:
                if body:
                    sections.append(TextSection("\n".join(body), page, current_heading))
                current_heading = match.group(1).strip()
                body = [line.strip()]
            elif line.strip():
                body.append(line)
        if body:
            sections.append(TextSection("\n".join(body), page, current_heading))
        return sections
