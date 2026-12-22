"""Turn an uploaded file into located lines: (page, line, text, bbox).

Every downstream citation (page X, lines Y–Z) is derived from these locations,
so parsers must never merge or reorder lines in ways that lose provenance.
"""

import re
import statistics
from pathlib import Path

import pymupdf

from app.ingestion.ocr import fix_ocr_digits, looks_like_text, ocr_pages
from app.ingestion.types import Layout, Line, ParsedDoc

SUPPORTED = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".epub": "application/epub+zip",
    ".txt": "text/plain",
    ".md": "text/markdown",
}

MIN_TEXT_CHARS = 20  # below this a PDF page is treated as scanned
_BULLETS = {"•", "◦", "▪", "■", "●", "○", "‣", "∙", "·", "–", "-", "*"}


class UnsupportedDocument(ValueError):
    pass


def parse(path: Path, ocr_languages: str = "eng", on_progress=None) -> ParsedDoc:
    """on_progress(done, total) is called while scanned pages are OCR'd."""
    ext = path.suffix.lower()
    if ext == ".pdf":
        return parse_pdf(path, ocr_languages, on_progress)
    if ext == ".docx":
        return parse_docx(path)
    if ext == ".epub":
        return parse_epub(path)
    if ext in (".txt", ".md"):
        return parse_text(path)
    raise UnsupportedDocument(f"Unsupported file type: {ext}")


# ---------------------------------------------------------------- PDF


def _dict_lines(d: dict) -> list[tuple[str, tuple, float]]:
    out = []
    for block in d.get("blocks", []):
        if block.get("type") != 0:
            continue
        for ln in block.get("lines", []):
            spans = ln.get("spans", [])
            text = "".join(s["text"] for s in spans).strip()
            if not text or text in _BULLETS:
                # a lone bullet glyph is its own PDF "line" but not a visual line of
                # text; keeping it would split sentences and shift line numbers
                continue
            size = max((s.get("size", 0) for s in spans), default=0)
            out.append((text, tuple(round(v, 1) for v in ln["bbox"]), size))
    return out


def parse_pdf(path: Path, ocr_languages: str, on_progress=None) -> ParsedDoc:
    doc = pymupdf.open(path)
    if doc.needs_pass:
        raise UnsupportedDocument("Password-protected PDF")
    lines: list[Line] = []
    ocr_pages_done: list[int] = []
    raw_pages: list[tuple[int, list[tuple[str, tuple, float]]]] = []
    page_sizes = {}
    labels: dict[int, str] = {}
    has_labels = bool(doc.get_page_labels())
    scanned: list[int] = []
    for page in doc:
        pno = page.number + 1
        page_sizes[pno] = (page.rect.width, page.rect.height)
        label = page.get_label() if has_labels else ""
        if label and label != str(pno):
            labels[pno] = label
        plines = _dict_lines(page.get_text("dict", sort=True))
        if sum(len(t) for t, _, _ in plines) < MIN_TEXT_CHARS:
            scanned.append(pno)
        raw_pages.append((pno, plines))

    if scanned:  # parallel OCR of image-only pages
        ocr = ocr_pages(str(path), scanned, ocr_languages, on_page=on_progress)
        for i, (pno, plines) in enumerate(raw_pages):
            if pno in ocr:
                olines = [
                    (fix_ocr_digits(t), bbox, size)
                    for t, bbox, size in _dict_lines(ocr[pno])
                    if looks_like_text(t)
                ]
                if olines:
                    raw_pages[i] = (pno, olines)
                    ocr_pages_done.append(pno)

    sizes = [s for _, pl in raw_pages for _, _, s in pl if s]
    body = statistics.median(sizes) if sizes else 0
    for pno, plines in raw_pages:
        for i, (text, bbox, size) in enumerate(plines, start=1):
            heading = bool(body) and size >= body * 1.25 and len(text) < 120
            lines.append(Line(pno, i, text, bbox, heading))

    meta_title = (doc.metadata or {}).get("title") or ""
    if not any(ln.text for ln in lines):
        raise UnsupportedDocument(
            "No text found. This looks like a scanned PDF and OCR is unavailable "
            "(install tesseract-ocr)."
        )
    return ParsedDoc(
        Layout.page_line,
        lines,
        doc.page_count,
        ocr_pages_done,
        meta_title or path.stem,
        page_sizes,
        labels,
    )


# ---------------------------------------------------------------- DOCX


def parse_docx(path: Path) -> ParsedDoc:
    import docx

    d = docx.Document(str(path))
    lines: list[Line] = []
    n = 0
    for p in d.paragraphs:
        text = p.text.strip()
        if not text:
            continue
        n += 1
        style = (p.style.name or "").lower() if p.style is not None else ""
        lines.append(Line(1, n, text, None, style.startswith(("heading", "title"))))
    for table in d.tables:  # tables appended after body paragraphs
        for row in table.rows:
            text = " | ".join(c.text.strip() for c in row.cells if c.text.strip())
            if text:
                n += 1
                lines.append(Line(1, n, text))
    title = (d.core_properties.title or "").strip() or path.stem
    return ParsedDoc(Layout.paragraph, lines, 1, [], title)


# ---------------------------------------------------------------- EPUB

_BLOCK_TAGS = ["h1", "h2", "h3", "h4", "h5", "h6", "p", "li", "blockquote", "pre"]


def parse_epub(path: Path) -> ParsedDoc:
    import ebooklib
    from bs4 import BeautifulSoup
    from ebooklib import epub

    book = epub.read_epub(str(path), options={"ignore_ncx": True})
    lines: list[Line] = []
    chapter = 0
    for item_id, _ in book.spine:
        item = book.get_item_with_id(item_id)
        if item is None or item.get_type() != ebooklib.ITEM_DOCUMENT:
            continue
        soup = BeautifulSoup(item.get_content(), "html.parser")
        paras = []
        for el in soup.find_all(_BLOCK_TAGS):
            if el.find(_BLOCK_TAGS):  # skip containers; their children are visited
                continue
            text = re.sub(r"\s+", " ", el.get_text(" ")).strip()
            if text:
                paras.append((text, el.name.startswith("h")))
        if not paras:
            continue
        chapter += 1
        for i, (text, heading) in enumerate(paras, start=1):
            lines.append(Line(chapter, i, text, None, heading))
    titles = book.get_metadata("DC", "title")
    title = titles[0][0] if titles else path.stem
    return ParsedDoc(Layout.chapter_paragraph, lines, chapter, [], title)


# ---------------------------------------------------------------- TXT / MD


def parse_text(path: Path) -> ParsedDoc:
    raw = path.read_bytes()
    for enc in ("utf-8", "utf-16", "cp1252", "latin-1"):
        try:
            content = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    is_md = path.suffix.lower() == ".md"
    lines = []
    for i, text in enumerate(content.splitlines(), start=1):
        t = text.strip()
        if t:
            lines.append(Line(1, i, t, None, is_md and t.startswith("#")))
    return ParsedDoc(Layout.line, lines, 1, [], path.stem)
