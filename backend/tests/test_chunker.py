import json

from app.ingestion.chunker import chunk, locate_span
from app.ingestion.cleaner import clean
from app.ingestion.parsers import parse
from app.ingestion.types import Layout, Line, ParsedDoc
from tests.fixtures_gen import body_line, make_pdf


def _doc(lines):
    return ParsedDoc(Layout.page_line, lines, page_count=max(ln.page for ln in lines))


def test_line_map_recovers_exact_page_and_line(tmp_path):
    doc = clean(parse(make_pdf(tmp_path / "b.pdf")))
    chunks = chunk(doc, max_tokens=60, overlap_tokens=10)
    target = body_line(3, 5)
    c = next(c for c in chunks if target in c.text)
    start = c.text.index(target)
    rows = locate_span(c.line_map_rows(), start, start + len(target))
    assert [(r[1], r[2]) for r in rows] == [(3, 5)]
    assert len(rows[0]) == 7  # offset, page, line + bbox


def test_span_across_lines_and_pages():
    lines = [Line(1, 1, "alpha beta"), Line(1, 2, "gamma delta"), Line(2, 1, "epsilon zeta")]
    c = chunk(_doc(lines), max_tokens=100)[0]
    s = c.text.index("delta")
    e = c.text.index("epsilon") + len("epsilon")
    assert [(r[1], r[2]) for r in locate_span(c.line_map_rows(), s, e)] == [(1, 2), (2, 1)]
    assert (c.page_start, c.line_start, c.page_end, c.line_end) == (1, 1, 2, 1)


def test_dehyphenation_keeps_offsets_consistent():
    lines = [Line(1, 1, "the quick infor-"), Line(1, 2, "mation flows")]
    c = chunk(_doc(lines))[0]
    assert "information flows" in c.text
    rows = c.line_map_rows()
    assert c.text[rows[1][0] :].startswith("mation")


def test_headings_start_chunks_and_set_section():
    lines = [
        Line(1, 1, "Intro", is_heading=True),
        Line(1, 2, "a " * 30),
        Line(1, 3, "Methods", is_heading=True),
        Line(1, 4, "b " * 30),
    ]
    chunks = chunk(_doc(lines), max_tokens=400)
    assert [c.section for c in chunks] == ["Intro", "Methods"]
    assert chunks[1].text.startswith("Methods")


def test_budget_and_overlap():
    lines = [Line(1, i, f"sentence number {i} with some words here.") for i in range(1, 60)]
    chunks = chunk(_doc(lines), max_tokens=50, overlap_tokens=15)
    assert len(chunks) > 3
    assert all(len(c.text.split()) * 1.3 <= 60 for c in chunks)
    # consecutive chunks overlap by at least one line
    assert chunks[0].line_map[-1].line >= chunks[1].line_map[0].line


def test_long_paragraph_split_keeps_line_ref():
    lines = [Line(1, 7, " ".join(f"Sentence {i} is here." for i in range(200)))]
    chunks = chunk(ParsedDoc(Layout.paragraph, lines), max_tokens=80, overlap_tokens=0)
    assert len(chunks) > 1 and all(c.line_start == 7 for c in chunks)
    json.dumps([c.line_map_rows() for c in chunks])  # serialisable
