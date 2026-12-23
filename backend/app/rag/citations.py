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

_TRANS = str.maketrans(
    {
        "‘": "'",
        "’": "'",
        "“": '"',
        "”": '"',
        "–": "-",
        "—": "-",
        "‐": "-",
        "‑": "-",
        "\u00ad": "",
        "•": " ",
        "◦": " ",
        "▪": " ",
    }
)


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


def _anchor_edges(q: str, s: str, ds: int, de: int, slack: int = 40) -> tuple[int, int]:
    """Fuzzy alignment windows are approximate: they can start a few chars early or
    stop before the last word. Re-anchor each edge on the quote's first / last two
    words when they occur near the window (normalized coordinates)."""
    words = q.split()
    if len(words) >= 3:
        head, tail = " ".join(words[:2]), " ".join(words[-2:])
        lo = max(0, ds - slack)
        i = s.find(head, lo, ds + slack + len(head))
        if i >= 0:
            ds = i
        j = s.rfind(tail, max(ds, de - slack - len(tail)), de + slack)
        if j >= 0:
            de = j + len(tail)
        else:  # last word alone (quote may have dropped a word like "the")
            last = words[-1]
            j = s.find(last, max(ds, de - slack), de + slack)
            if j >= 0:
                de = j + len(last)
    return ds, max(de, ds + 1)


_ELLIPSIS = re.compile(r"\s*(?:\.\s?\.\s?\.|…|\[\.\.\.\])\s*")


def find_quote(quote: str, source: str) -> tuple[int, int, float] | None:
    """Locate `quote` in `source`. Returns (start, end, score) in source coordinates.

    LLMs often shorten quotes with "..." ("A ... B"). Each fragment must then be
    found, in order, in the same source; the span covers first to last fragment."""
    parts = [p for p in _ELLIPSIS.split(quote.strip().strip("\"'«»“”").strip()) if p.strip()]
    if len(parts) > 1:
        # every fragment must be verbatim in this same passage; models sometimes list
        # them out of order, which is still valid proof
        spans, scores = [], []
        for part in parts:
            if len(_normalize(part)[0]) < MIN_QUOTE_CHARS:
                continue  # tiny fragment ("and") proves nothing; skip it
            hit = _find_one(part, source)
            if hit is None:
                return None
            spans.append((hit[0], hit[1]))
            scores.append(hit[2])
        if not spans:
            return None
        return min(a for a, _ in spans), max(b for _, b in spans), min(scores)
    return _find_one(quote, source)


def _find_one(quote: str, source: str) -> tuple[int, int, float] | None:
    q, _ = _normalize(quote.strip().strip("\"'«»…“”").strip())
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
    ds, de = _anchor_edges(q, s, al.dest_start, al.dest_end)
    start, end = smap[ds], smap[de - 1] + 1
    # fuzzy alignment can clip a character or two at the edges ("n certain" for
    # "In certain"): snap the span outwards to whole words
    while start > 0 and source[start - 1].isalnum():
        start -= 1
    while end < len(source) and source[end].isalnum():
        end += 1
    return start, end, round(al.score, 1)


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


def location_label(
    layout: str, p1: int, l1: int, p2: int, l2: int, labels: dict | None = None
) -> str:
    if layout == Layout.page_line:

        def pg(p: int) -> str:  # "page 229 (printed p. 205)" when the book prints numbers
            printed = (labels or {}).get(str(p)) or (labels or {}).get(p)
            if printed and printed != str(p):
                return f"page {p} (printed p. {printed})"
            return f"page {p}"

        if p1 == p2:
            return f"{pg(p1)}, line {l1}" if l1 == l2 else f"{pg(p1)}, lines {l1}–{l2}"
        return f"{pg(p1)} line {l1} – {pg(p2)} line {l2}"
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
    page_labels: dict | None = None,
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
        quote=" ".join(chunk_text[start:end].split()),  # PDF line breaks -> one readable line
        page_start=first[1],
        line_start=first[2],
        page_end=last[1],
        line_end=last[2],
        location=location_label(layout, first[1], first[2], last[1], last[2], page_labels),
        layout=layout,
        score=score,
        boxes=boxes,
    )


_MARK = re.compile(r"\[(\d+(?:\s*[,;]\s*\d+)*)\]")


def strip_unverified_markers(answer: str, verified: set[int]) -> str:
    """Remove markers whose evidence failed verification. Models also write groups such as
    "[2, 3]"; those become "[2][3]" so each number is checked and can be opened on its own."""

    def keep(m: re.Match) -> str:
        return "".join(f"[{n}]" for n in re.findall(r"\d+", m.group(1)) if int(n) in verified)

    return _MARK.sub(keep, answer)
