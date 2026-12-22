import pytest

from app.ingestion.cleaner import clean
from app.ingestion.ocr import tesseract_available
from app.ingestion.parsers import UnsupportedDocument, parse
from app.ingestion.types import Layout
from tests.fixtures_gen import (
    LINES_PER_PAGE,
    body_line,
    make_docx,
    make_epub,
    make_pdf,
    make_scanned_pdf,
)


def test_pdf_lines_have_page_line_and_bbox(tmp_path):
    doc = clean(parse(make_pdf(tmp_path / "b.pdf")))
    assert doc.layout == Layout.page_line and doc.page_count == 4
    texts = [ln.text for ln in doc.lines]
    # running header and page-number footer are removed
    assert "The Test Book" not in texts
    assert not any(t.strip().isdigit() for t in texts)
    # page 3 line 5 is exactly the 5th body line (no header shifting the count)
    p3 = [ln for ln in doc.lines if ln.page == 3]
    assert len(p3) == LINES_PER_PAGE
    assert p3[4].line == 5 and p3[4].text == body_line(3, 5)
    assert p3[4].bbox is not None and p3[4].bbox[1] < p3[5].bbox[1]


def test_pdf_heading_detected(tmp_path):
    doc = clean(parse(make_pdf(tmp_path / "b.pdf")))
    first = next(ln for ln in doc.lines if ln.page == 1)
    assert first.text == "Chapter One" and first.is_heading


def test_docx_paragraph_numbers(tmp_path):
    doc = parse(make_docx(tmp_path / "r.docx"))
    assert doc.layout == Layout.paragraph
    assert [(ln.line, ln.text) for ln in doc.lines] == [
        (1, "Report Title"),
        (2, "First paragraph about revenue growth."),
        (3, "Second paragraph about costs."),
    ]
    assert doc.lines[0].is_heading


def test_epub_chapters_and_paragraphs(tmp_path):
    doc = parse(make_epub(tmp_path / "n.epub"))
    assert doc.layout == Layout.chapter_paragraph and doc.title == "Tiny Novel"
    owl = next(ln for ln in doc.lines if "owl" in ln.text)
    assert (owl.page, owl.line) == (2, 2)


def test_text_real_line_numbers(tmp_path):
    p = tmp_path / "notes.md"
    p.write_text("# Title\n\nalpha\n\nbeta\n")
    doc = parse(p)
    assert [(ln.line, ln.text) for ln in doc.lines] == [(1, "# Title"), (3, "alpha"), (5, "beta")]


def test_unsupported(tmp_path):
    p = tmp_path / "x.exe"
    p.write_bytes(b"MZ")
    with pytest.raises(UnsupportedDocument):
        parse(p)


@pytest.mark.skipif(not tesseract_available(), reason="tesseract not installed")
def test_scanned_pdf_ocr(tmp_path):
    doc = parse(make_scanned_pdf(tmp_path / "s.pdf"), "eng")
    assert doc.ocr_pages == [1]
    assert "4200" in " ".join(ln.text for ln in doc.lines)


@pytest.mark.skipif(tesseract_available(), reason="only when tesseract is missing")
def test_scanned_pdf_without_ocr_fails_clearly(tmp_path):
    with pytest.raises(UnsupportedDocument, match="scanned"):
        parse(make_scanned_pdf(tmp_path / "s.pdf"), "eng")
