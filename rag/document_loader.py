import io
import re
from zipfile import BadZipFile, ZipFile

from docx import Document
from pypdf import PdfReader


def extract_pages(filename: str, data: bytes, max_expanded_bytes: int = 52428800, max_pdf_pages: int = 300) -> list[tuple[int | None, str]]:
    suffix = filename.rsplit(".", 1)[-1].lower()
    if suffix == "pdf":
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise ValueError("Encrypted PDFs are not supported.")
        if len(reader.pages) > max_pdf_pages:
            raise ValueError("PDF has too many pages.")
        pages = [(number, page.extract_text() or "") for number, page in enumerate(reader.pages, 1)]
    elif suffix == "docx":
        try:
            with ZipFile(io.BytesIO(data)) as archive:
                entries = archive.infolist()
                if len(entries) > 10000 or sum(entry.file_size for entry in entries) > max_expanded_bytes:
                    raise ValueError("DOCX expands beyond the document processing limit.")
                if any(entry.flag_bits & 1 for entry in entries):
                    raise ValueError("Encrypted DOCX files are not supported.")
        except BadZipFile:
            raise ValueError("Invalid DOCX archive.") from None
        document = Document(io.BytesIO(data))
        pages = [(None, "\n".join(paragraph.text for paragraph in document.paragraphs))]
    elif suffix in {"txt", "md"}:
        pages = [(None, data.decode("utf-8-sig"))]
    else:
        raise ValueError("Unsupported file type.")
    pages = [(number, re.sub(r"[ \t]+", " ", text).strip()) for number, text in pages]
    pages = [(number, text) for number, text in pages if text]
    if not pages:
        raise ValueError("No text found. Scanned PDFs require OCR before upload.")
    return pages