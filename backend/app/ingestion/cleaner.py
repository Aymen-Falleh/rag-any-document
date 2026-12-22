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
        p: {i for i, ln in enumerate(pl) if _in_margin(ln, i, len(pl), height(p))}
        for p, pl in pages.items()
    }
    counts: Counter[str] = Counter()
    for p, pl in pages.items():
        counts.update({_norm(pl[i].text) for i in margin_lines[p]})
    threshold = max(3, int(len(pages) * 0.5))
    repeated = {k for k, c in counts.items() if c >= threshold}

    out: list[Line] = []
    for p in sorted(pages):
        kept = [
            ln
            for i, ln in enumerate(pages[p])
            if not (
                i in margin_lines[p] and (_norm(ln.text) in repeated or _PAGE_NUM.match(ln.text))
            )
        ]
        for j, ln in enumerate(kept, start=1):
            out.append(Line(ln.page, j, ln.text, ln.bbox, ln.is_heading))
    doc.lines = out
    return doc
