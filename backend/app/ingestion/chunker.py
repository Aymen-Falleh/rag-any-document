"""Structure-aware chunking that preserves line provenance.

Each chunk carries a `line_map`: for every source line it contains, the char
offset where that line starts inside `chunk.text`, plus page/line/bbox. Given any
character span in the chunk (e.g. a verified quote) we can recover exactly which
page and lines it came from.
"""

import re
from dataclasses import dataclass, field

from app.ingestion.types import Line, ParsedDoc

_SENT = re.compile(r"(?<=[.!?…])\s+")
_HYPHENS = ("-", "\u2010", "\u2011", "\u00ad")


def est_tokens(text: str) -> int:
    return max(1, int(len(text.split()) * 1.3))


@dataclass
class LineRef:
    offset: int
    page: int
    line: int
    bbox: tuple | None


@dataclass
class ChunkData:
    ord: int
    section: str
    text: str
    line_map: list[LineRef] = field(default_factory=list)

    @property
    def page_start(self) -> int:
        return self.line_map[0].page

    @property
    def line_start(self) -> int:
        return self.line_map[0].line

    @property
    def page_end(self) -> int:
        return self.line_map[-1].page

    @property
    def line_end(self) -> int:
        return self.line_map[-1].line

    def line_map_rows(self) -> list[list]:
        return [[r.offset, r.page, r.line, *(r.bbox or ())] for r in self.line_map]


def _split_long(line: Line, max_tokens: int) -> list[Line]:
    """A single line/paragraph longer than the budget is split on sentences."""
    parts, cur = [], ""
    for sent in _SENT.split(line.text):
        if cur and est_tokens(cur + " " + sent) > max_tokens:
            parts.append(cur)
            cur = sent
        else:
            cur = f"{cur} {sent}".strip()
    if cur:
        parts.append(cur)
    return [Line(line.page, line.line, p, line.bbox, line.is_heading) for p in parts]


class _Builder:
    def __init__(self):
        self.lines: list[Line] = []

    def tokens(self) -> int:
        return sum(est_tokens(ln.text) for ln in self.lines)

    def render(self, ord_: int, section: str) -> ChunkData:
        text, refs = "", []
        for ln in self.lines:
            # de-hyphenate across lines; books use ASCII "-" but also U+2010 "‐",
            # U+2011 and soft hyphens ("sys‐\ntem" -> "system")
            if text.endswith(_HYPHENS) and ln.text[:1].islower():
                text = text[:-1]
            elif text:
                text += "\n"
            refs.append(LineRef(len(text), ln.page, ln.line, ln.bbox))
            text += ln.text
        return ChunkData(ord_, section, text, refs)


def chunk(doc: ParsedDoc, max_tokens: int = 400, overlap_tokens: int = 60) -> list[ChunkData]:
    out: list[ChunkData] = []
    section = ""
    b = _Builder()

    def flush(keep_overlap: bool):
        nonlocal b
        if not b.lines or all(ln.is_heading for ln in b.lines):
            return
        out.append(b.render(len(out), section))
        tail: list[Line] = []
        if keep_overlap:
            for ln in reversed(b.lines):
                if sum(est_tokens(t.text) for t in tail) + est_tokens(ln.text) > overlap_tokens:
                    break
                tail.insert(0, ln)
        b = _Builder()
        b.lines = tail

    for raw in doc.lines:
        if raw.is_heading:
            flush(keep_overlap=False)
            b.lines = []
            section = raw.text[:200]
            b.lines.append(raw)  # heading leads the chunk, gives context to the embedding
            continue
        pieces = _split_long(raw, max_tokens) if est_tokens(raw.text) > max_tokens else [raw]
        for ln in pieces:
            if b.lines and b.tokens() + est_tokens(ln.text) > max_tokens:
                flush(keep_overlap=True)
            b.lines.append(ln)
    flush(keep_overlap=False)
    return out


def locate_span(line_map: list[list], start: int, end: int) -> list[list]:
    """Return the line_map rows covering chunk text span [start, end)."""
    rows = []
    for i, row in enumerate(line_map):
        line_start = row[0]
        line_end = line_map[i + 1][0] if i + 1 < len(line_map) else float("inf")
        if line_start < end and line_end > start:
            rows.append(row)
    return rows
