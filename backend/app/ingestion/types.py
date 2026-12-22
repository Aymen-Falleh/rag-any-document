from dataclasses import dataclass, field
from enum import StrEnum


class Layout(StrEnum):
    """How locations are expressed for a document type."""

    page_line = "page_line"  # PDF: page X, line Y
    paragraph = "paragraph"  # DOCX: paragraph N
    chapter_paragraph = "chapter_paragraph"  # EPUB: chapter C, paragraph N
    line = "line"  # TXT/MD: line N


BBox = tuple[float, float, float, float]


@dataclass
class Line:
    page: int  # 1-based page (PDF), chapter (EPUB), or 1 (DOCX/TXT)
    line: int  # 1-based line number within the page / paragraph number / file line
    text: str
    bbox: BBox | None = None
    is_heading: bool = False


@dataclass
class ParsedDoc:
    layout: Layout
    lines: list[Line]
    page_count: int = 1
    ocr_pages: list[int] = field(default_factory=list)
    title: str = ""
    page_sizes: dict[int, tuple[float, float]] = field(default_factory=dict)
    # printed page number per PDF page ("207", "xiv"), when the book has one
    page_labels: dict[int, str] = field(default_factory=dict)
