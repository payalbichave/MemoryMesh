from io import BytesIO

import pytest
from pypdf import PdfWriter

from app.config import settings
from app.services import documents


def scanned_blank_pdf(page_count=1):
    writer = PdfWriter()
    for _ in range(page_count):
        writer.add_blank_page(width=612, height=792)
    buffer = BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def test_scanned_pdf_ocr_text_keeps_page_location(monkeypatch):
    content = scanned_blank_pdf()
    monkeypatch.setattr(documents, "ocr_runtime_available", lambda: True)
    calls = []

    def recognize(pdf, page_index):
        calls.append(page_index)
        return "Server E uses Python 3.14"

    monkeypatch.setattr(documents, "ocr_pdf_page", recognize)
    sections, pages, warnings = documents.extract_pdf_sections(content)
    assert sections == [("page 1 (OCR)", "Server E uses Python 3.14")]
    assert pages == [1]
    assert warnings == []
    assert calls == [0]


def test_scanned_pdf_without_ocr_runtime_fails_explicitly(monkeypatch):
    monkeypatch.setattr(settings, "ocr_enabled", True)
    monkeypatch.setattr(documents, "ocr_runtime_available", lambda: False)
    with pytest.raises(documents.OCRUnavailableError, match="no selectable text"):
        documents.extract_pdf_sections(scanned_blank_pdf())


def test_scanned_pdf_ocr_page_limit_is_enforced(monkeypatch):
    monkeypatch.setattr(settings, "max_ocr_pages", 1)
    monkeypatch.setattr(documents, "ocr_runtime_available", lambda: True)
    with pytest.raises(documents.OCRPageLimitError, match="configured OCR limit"):
        documents.extract_pdf_sections(scanned_blank_pdf(page_count=2))
