"""OCR for scanned PDF pages via Tesseract (through PyMuPDF), keeping line bboxes."""

import logging
import shutil

import pymupdf

log = logging.getLogger(__name__)


def tesseract_available() -> bool:
    return shutil.which("tesseract") is not None


def ocr_page_dict(page: "pymupdf.Page", languages: str, dpi: int = 300) -> dict | None:
    """Return a get_text('dict') structure produced by OCR, or None if OCR is unavailable."""
    if not tesseract_available():
        return None
    try:
        tp = page.get_textpage_ocr(language=languages, dpi=dpi, full=True)
        return page.get_text("dict", textpage=tp, sort=True)
    except Exception as exc:  # noqa: BLE001 - tesseract missing language packs, etc.
        log.warning("OCR failed on page %s: %s", page.number + 1, exc)
        return None
