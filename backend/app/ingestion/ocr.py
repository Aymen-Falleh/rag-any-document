"""OCR for scanned PDF pages via Tesseract (through PyMuPDF), keeping line bboxes.

Scanned books can have hundreds of pages, so pages are OCR'd in parallel worker
processes (Tesseract pinned to one thread each), every page has a time cap
(decorative covers can take minutes and yield junk), and junk lines are dropped.
"""

import logging
import multiprocessing as mp
import os
import re
import shutil

log = logging.getLogger(__name__)

# 200 dpi is ~1.3x faster, but in real books it misreads digits ("$1o million"),
# and numbers are exactly what people ask about
OCR_DPI = 300
PAGE_TIMEOUT_S = 30


def tesseract_available() -> bool:
    return shutil.which("tesseract") is not None


_WORD = re.compile(r"[^\W\d_]{2,}")
_NUMLIKE = re.compile(r"(?<![^\W\d_])[\d$£€’'][\doOlI,.]*(?![^\W\d_])")


def fix_ocr_digits(line: str) -> str:
    """Old-style book figures make Tesseract read 0 as "o" and 1 as "l" inside numbers
    ("$1o million", "’o2"). Only tokens that already contain a real digit are touched,
    so words are never changed."""

    def fix(m: re.Match) -> str:
        tok = m.group(0)
        if not any(ch.isdigit() for ch in tok):
            return tok
        return tok.translate(str.maketrans({"o": "0", "O": "0", "l": "1", "I": "1"}))

    return _NUMLIKE.sub(fix, line)


def looks_like_text(line: str) -> bool:
    """Reject OCR noise from images: needs real words and mostly letters."""
    s = line.strip()
    if not s:
        return False
    letters = sum(ch.isalpha() for ch in s)
    words = _WORD.findall(s)
    return bool(words) and letters / len(s) >= 0.5 and max(map(len, words)) >= 3


def _ocr_one(args) -> tuple[int, dict | None]:
    path, pno, languages, dpi = args
    import pymupdf

    try:
        page = pymupdf.open(path)[pno - 1]
        tp = page.get_textpage_ocr(language=languages, dpi=dpi, full=True)
        return pno, page.get_text("dict", textpage=tp, sort=True)
    except Exception as exc:  # noqa: BLE001 - missing language pack, corrupt image...
        return pno, {"error": str(exc)}


def _init_worker():
    os.environ["OMP_THREAD_LIMIT"] = "1"


def ocr_pages(
    path: str, pages: list[int], languages: str, dpi: int = OCR_DPI, on_page=None
) -> dict[int, dict]:
    """OCR the given 1-based pages in parallel. Returns {page: text dict}; failed or
    timed-out pages are omitted."""
    if not pages or not tesseract_available():
        return {}
    workers = max(1, min(len(pages), (os.cpu_count() or 2) - 2))
    out: dict[int, dict] = {}
    ctx = mp.get_context("spawn")  # never fork a process that holds model/server threads
    pool = ctx.Pool(workers, initializer=_init_worker)
    try:
        pending = {pno: pool.apply_async(_ocr_one, ((path, pno, languages, dpi),)) for pno in pages}
        for done, (pno, res) in enumerate(pending.items(), start=1):
            if on_page:
                on_page(done - 1, len(pages))
            try:
                _, d = res.get(timeout=PAGE_TIMEOUT_S)
            except mp.TimeoutError:
                log.warning("OCR timeout on page %s, skipped", pno)
                continue
            if d and "error" not in d:
                out[pno] = d
            elif d:
                log.warning("OCR failed on page %s: %s", pno, d["error"])
    finally:
        pool.terminate()  # kills any page still stuck past its timeout
    return out
