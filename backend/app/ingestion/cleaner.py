"""Remove running headers/footers and bare page numbers from PDF pages.

A line is a header/footer candidate only if it sits in the top or bottom margin
of the page (by bbox position) and is short. Candidates repeated across many
pages (digits normalised, so "Chapter 3 · 41" matches "Chapter 3 · 42") or that
are bare page numbers are removed. Line numbers are re-assigned afterwards so
"line N" counts body lines from the top of the page.
"""

import re
from collections import Counter, defaultdict

from app.ingestion.types import Layout, Line, ParsedDoc

_PAGE_NUM = re.compile(r"^(page\s*)?[-–]?\s*\d{1,4}\s*[-–]?(\s*(/|of)\s*\d+)?$", re.IGNORECASE)
MARGIN = 0.10  # top/bottom fraction of the page height
MAX_LEN = 80
EDGE = 2  # fallback when no geometry: first/last N lines


def _norm(text: str) -> str:
    return re.sub(r"\d+", "#", text.lower()).strip()


def _in_margin(ln: Line, idx: int, n: int, height: float | None) -> bool:
    if len(ln.text) > MAX_LEN:
        return False
    if ln.bbox and height:
        return ln.bbox[3] <= height * MARGIN or ln.bbox[1] >= height * (1 - MARGIN)
    return idx < EDGE or idx >= n - EDGE


def clean(doc: ParsedDoc) -> ParsedDoc:
    if doc.layout != Layout.page_line:
        return doc
    pages: dict[int, list[Line]] = defaultdict(list)
    for ln in doc.lines:
        pages[ln.page].append(ln)

    def height(p):
        return doc.page_sizes.get(p, (0, 0))[1] or None

    margin_lines = {
        p: {
            i
            for i, ln in enumerate(pl)
            if not ln.is_heading and _in_margin(ln, i, len(pl), height(p))
        }
        for p, pl in pages.items()
    }
    counts: Counter[str] = Counter()
    for p, pl in pages.items():
        counts.update({_norm(pl[i].text) for i in margin_lines[p]})
    # Books alternate running headers (title on even pages, chapter title on odd
    # pages), so a header can appear on <50% of pages, or only within one chapter.
    # Short, non-heading margin text repeated on 3+ pages is treated as a header.
    repeated = {k for k, c in counts.items() if c >= 3}

    out: list[Line] = []
    printed: dict[int, int] = {}  # PDF page -> number printed in its margin
    for p in sorted(pages):
        kept = []
        for i, ln in enumerate(pages[p]):
            if i in margin_lines[p] and (_norm(ln.text) in repeated or _PAGE_NUM.match(ln.text)):
                m = _NUM.search(ln.text)
                if m and p not in printed:
                    printed[p] = int(m.group(0))
                continue
            kept.append(ln)
        for j, ln in enumerate(kept, start=1):
            out.append(Line(ln.page, j, ln.text, ln.bbox, ln.is_heading))
    doc.lines = out
    if not doc.page_labels:
        doc.page_labels = infer_page_labels(printed)
    return doc


_NUM = re.compile(r"(?<!\d)\d{1,4}(?!\d)")


def infer_page_labels(printed: dict[int, int], min_support: int = 3) -> dict[int, str]:
    """Printed page = PDF page + constant offset across the body of a book. Take the
    most common offset among detected numbers (robust to OCR misreads and stray
    digits) and apply it to every page between the first and last supporting page."""
    offsets = Counter(n - p for p, n in printed.items())
    if not offsets:
        return {}
    offset, support = offsets.most_common(1)[0]
    if support < min_support:
        return {}
    pages_ok = [p for p, n in printed.items() if n - p == offset]
    return {p: str(p + offset) for p in range(min(pages_ok), max(pages_ok) + 1) if p + offset > 0}
