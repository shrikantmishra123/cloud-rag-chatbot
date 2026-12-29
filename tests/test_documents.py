import io
from zipfile import ZIP_DEFLATED, ZipFile

import pytest
from docx import Document

from rag.document_loader import extract_pages


def test_text_and_markdown():
    assert extract_pages("notes.md", b" hello   world ") == [(None, "hello world")]


def test_docx():
    document = Document()
    document.add_paragraph("Document text")
    output = io.BytesIO()
    document.save(output)
    assert extract_pages("notes.docx", output.getvalue()) == [(None, "Document text")]


def test_empty_document():
    with pytest.raises(ValueError, match="OCR"):
        extract_pages("empty.txt", b"   ")


def test_docx_expansion_is_limited_before_parsing():
    output = io.BytesIO()
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        archive.writestr("large.xml", "a" * 10000)
    with pytest.raises(ValueError, match="expands beyond"):
        extract_pages("compressed.docx", output.getvalue(), max_expanded_bytes=1000)