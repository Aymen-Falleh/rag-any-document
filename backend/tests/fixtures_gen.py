"""Generate small test documents with known content at known locations."""

from pathlib import Path

import pymupdf

BOOK_PAGES = 4
LINES_PER_PAGE = 8


def body_line(page: int, line: int) -> str:
    return f"Page {page} body line {line} about topic{page}x{line}."


def make_pdf(path: Path, pages: int = BOOK_PAGES, header: str = "The Test Book") -> Path:
    doc = pymupdf.open()
    for p in range(1, pages + 1):
        page = doc.new_page()
        page.insert_text((72, 40), header, fontsize=9)  # running header
        y = 90
        if p == 1:
            page.insert_text((72, y), "Chapter One", fontsize=20)  # heading
            y += 30
        for ln in range(1, LINES_PER_PAGE + 1):
            page.insert_text((72, y), body_line(p, ln), fontsize=11)
            y += 18
        page.insert_text((300, 800), str(p), fontsize=9)  # page-number footer
    doc.save(path)
    return path


def make_scanned_pdf(path: Path, text: str = "Scanned invoice total is 4200 dinars") -> Path:
    """A PDF whose only page is an image (no text layer)."""
    src = pymupdf.open()
    page = src.new_page()
    page.insert_text((72, 100), text, fontsize=28)
    pix = page.get_pixmap(dpi=200)
    out = pymupdf.open()
    img_page = out.new_page(width=page.rect.width, height=page.rect.height)
    img_page.insert_image(img_page.rect, pixmap=pix)
    out.save(path)
    return path


def make_docx(path: Path) -> Path:
    import docx

    d = docx.Document()
    d.add_heading("Report Title", level=1)
    d.add_paragraph("First paragraph about revenue growth.")
    d.add_paragraph("")
    d.add_paragraph("Second paragraph about costs.")
    d.save(str(path))
    return path


def make_epub(path: Path) -> Path:
    from ebooklib import epub

    book = epub.EpubBook()
    book.set_identifier("id1")
    book.set_title("Tiny Novel")
    book.set_language("en")
    c1 = epub.EpubHtml(title="One", file_name="c1.xhtml", lang="en")
    c1.content = "<h1>One</h1><p>The fox ran.</p><p>The dog slept.</p>"
    c2 = epub.EpubHtml(title="Two", file_name="c2.xhtml", lang="en")
    c2.content = "<h1>Two</h1><p>The owl watched the moon.</p>"
    for c in (c1, c2):
        book.add_item(c)
    book.toc = (c1, c2)
    book.spine = [c1, c2]
    book.add_item(epub.EpubNcx())
    book.add_item(epub.EpubNav())
    epub.write_epub(str(path), book)
    return path
