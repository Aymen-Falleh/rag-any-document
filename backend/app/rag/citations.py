"""Verify LLM-provided quotes against the source text and compute their exact location.

The LLM only says "chunk X supports this, quote: '...'". We locate that quote in
the stored chunk text ourselves (exact, then fuzzy), take the *source* text of
the matched span as the displayed quote, and map it through the chunk's line_map
to page / line numbers and bounding boxes. The LLM never produces locations, so
a hallucinated page number is impossible; a hallucinated quote is dropped.
"""

import json
import re
import unicodedata
from dataclasses import asdict, dataclass

from rapidfuzz import fuzz

from app.ingestion.chunker import locate_span
from app.ingestion.types import Layout

FUZZY_MIN = 90.0
MIN_QUOTE_CHARS = 8

_TRANS = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-", "\u00ad": ""})


def _normalize(text: str) -> tuple[str, list[int]]:
    """Lowercase, unify quotes/dashes, collapse whitespace. Returns text + index map
    from each normalized char to its position in the original string."""
    out, idx = [], []
    prev_space = True
    for i, ch in enumerate(text):
        ch = unicodedata.normalize("NFKC", ch).translate(_TRANS).lower()
        for c in ch:
            if c.isspace():
                if prev_space:
                    continue
                c, prev_space = " ", True
            else:
                prev_space = False
            out.append(c)
            idx.append(i)
    while out and out[-1] == " ":
        out.pop()
        idx.pop()
    return "".join(out), idx


def find_quote(quote: str, source: str) -> tuple[int, int, float] | None:
    """Locate `quote` in `source`. Returns (start, end, score) in source coordinates."""
    q, _ = _normalize(quote.strip().strip("\"'«»…").strip())
    if len(q) < MIN_QUOTE_CHARS:
        return None
    s, smap = _normalize(source)
    if not s:
        return None
    pos = s.find(q)
    if pos >= 0:
        return smap[pos], smap[pos + len(q) - 1] + 1, 100.0
    al = fuzz.partial_ratio_alignment(q, s)
    if al is None or al.score < FUZZY_MIN or al.dest_end <= al.dest_start:
        return None
    return smap[al.dest_start], smap[al.dest_end - 1] + 1, round(al.score, 1)


@dataclass
class Evidence:
    n: int
    document_id: str
    filename: str
    chunk_id: str
    quote: str  # verbatim source text, not the LLM's paraphrase
    page_start: int
    line_start: int
    page_end: int
    line_end: int
    location: str  # human label: "page 42, lines 12–15"
    layout: str
    score: float
    boxes: list  # [[page, x0, y0, x1, y1], ...] for PDF highlighting

    def to_dict(self) -> dict:
        return asdict(self)


def location_label(layout: str, p1: int, l1: int, p2: int, l2: int) -> str:
    if layout == Layout.page_line:
        if p1 == p2:
            return f"page {p1}, line {l1}" if l1 == l2 else f"page {p1}, lines {l1}–{l2}"
        return f"page {p1} line {l1} – page {p2} line {l2}"
    if layout == Layout.chapter_paragraph:
        if p1 == p2:
            return f"chapter {p1}, paragraph {l1}" + ("" if l1 == l2 else f"–{l2}")
        return f"chapter {p1} paragraph {l1} – chapter {p2} paragraph {l2}"
    unit = "paragraph" if layout == Layout.paragraph else "line"
    return f"{unit} {l1}" if l1 == l2 else f"{unit}s {l1}–{l2}"


def verify(
    n: int,
    quote: str,
    chunk_text: str,
    line_map_json: str,
    *,
    document_id: str,
    filename: str,
    chunk_id: str,
    layout: str,
) -> Evidence | None:
    hit = find_quote(quote, chunk_text)
    if hit is None:
        return None
    start, end, score = hit
    rows = locate_span(json.loads(line_map_json), start, end)
    if not rows:
        return None
    first, last = rows[0], rows[-1]
    boxes = [[r[1], *r[3:7]] for r in rows if len(r) >= 7]
    return Evidence(
        n=n,
        document_id=document_id,
        filename=filename,
        chunk_id=chunk_id,
        quote=chunk_text[start:end],
        page_start=first[1],
        line_start=first[2],
        page_end=last[1],
        line_end=last[2],
        location=location_label(layout, first[1], first[2], last[1], last[2]),
        layout=layout,
        score=score,
        boxes=boxes,
    )


_MARK = re.compile(r"\[(\d+)\]")


def strip_unverified_markers(answer: str, verified: set[int]) -> str:
    """Remove [n] markers whose evidence failed verification."""
    return _MARK.sub(lambda m: m.group(0) if int(m.group(1)) in verified else "", answer)
