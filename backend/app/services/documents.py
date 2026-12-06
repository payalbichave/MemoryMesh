"""Document extraction helpers, including optional, bounded PDF OCR."""

import math
import shutil
from pathlib import Path
from io import BytesIO

from pypdf import PdfReader

from ..config import settings


class OCRUnavailableError(RuntimeError):
    pass


class OCRPageLimitError(RuntimeError):
    pass


def ocr_runtime_available() -> bool:
    command = settings.tesseract_cmd
    return bool(settings.ocr_enabled and (shutil.which(command) or Path(command).is_file()))


def ocr_pdf_page(content: bytes, page_index: int) -> str:
    if not ocr_runtime_available():
        raise OCRUnavailableError("PDF OCR is disabled or Tesseract is not installed")
    try:
        import pypdfium2 as pdfium
        import pytesseract
    except Exception as exc:
        raise OCRUnavailableError("PDF OCR dependencies are unavailable") from exc

    if settings.tesseract_cmd != "tesseract":
        pytesseract.pytesseract.tesseract_cmd = settings.tesseract_cmd
    document = page = bitmap = image = None
    try:
        document = pdfium.PdfDocument(content)
        page = document[page_index]
        width, height = page.get_size()
        if width <= 0 or height <= 0:
            return ""
        scale = min(settings.ocr_dpi / 72, math.sqrt(settings.ocr_max_pixels / (width * height)))
        bitmap = page.render(scale=max(0.5, scale))
        image = bitmap.to_pil()
        return pytesseract.image_to_string(image, lang=settings.ocr_language, config="--psm 6", timeout=settings.ocr_timeout_seconds)
    except pytesseract.TesseractNotFoundError as exc:
        raise OCRUnavailableError("Tesseract executable could not be started") from exc
    except RuntimeError:
        raise
    except Exception as exc:
        raise OCRUnavailableError("The PDF rendering or OCR runtime is unavailable") from exc
    finally:
        if image is not None:
            image.close()
        if bitmap is not None and hasattr(bitmap, "close"):
            bitmap.close()
        if page is not None:
            page.close()
        if document is not None:
            document.close()


MAX_PDF_PAGES = 300


class PDFTooLargeError(RuntimeError):
    pass


def extract_pdf_sections(content: bytes) -> tuple[list[tuple[str, str]], list[int], list[str]]:
    reader = PdfReader(BytesIO(content))
    if len(reader.pages) > MAX_PDF_PAGES:
        raise PDFTooLargeError(f"This PDF has {len(reader.pages)} pages; the limit is {MAX_PDF_PAGES}. Split it into smaller files.")
    sections = [(f"page {index + 1}", page.extract_text() or "") for index, page in enumerate(reader.pages)]
    blank_pages = [index for index, (_, text) in enumerate(sections) if not text.strip()]
    if not blank_pages:
        return sections, [], []

    has_selectable_text = any(text.strip() for _, text in sections)
    if not settings.ocr_enabled or not ocr_runtime_available():
        if not has_selectable_text:
            raise OCRUnavailableError("This PDF has no selectable text. Enable OCR and install Tesseract to read scanned pages.")
        return sections, [], ["Some pages have no selectable text and were skipped because OCR is unavailable."]

    if len(blank_pages) > settings.max_ocr_pages:
        raise OCRPageLimitError(f"This document has {len(blank_pages)} scanned pages; the configured OCR limit is {settings.max_ocr_pages} pages.")

    ocr_pages, warnings = [], []
    for index in blank_pages:
        try:
            text = ocr_pdf_page(content, index)
            sections[index] = (f"page {index + 1} (OCR)", text)
            ocr_pages.append(index + 1)
        except OCRUnavailableError:
            if not has_selectable_text:
                raise
            warnings.append(f"Page {index + 1} was skipped because the OCR runtime is unavailable.")
        except RuntimeError:
            if not has_selectable_text:
                raise OCRUnavailableError(f"OCR timed out or failed on page {index + 1}; no statements were stored.")
            warnings.append(f"OCR timed out or failed on page {index + 1}; selectable-text pages were still processed.")
    return sections, ocr_pages, warnings
