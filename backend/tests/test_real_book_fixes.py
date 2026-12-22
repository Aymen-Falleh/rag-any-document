"""Regressions found while testing on real books (DDIA, Blink, ...)."""

import pymupdf

from app.ingestion.chunker import chunk
from app.ingestion.cleaner import clean
from app.ingestion.ocr import fix_ocr_digits, looks_like_text
from app.ingestion.parsers import parse
from app.ingestion.types import Layout, Line, ParsedDoc
from app.rag.citations import find_quote, verify


def test_unicode_hyphen_dehyphenation():
    doc = ParsedDoc(Layout.page_line, [Line(1, 1, "if the sys\u2010"), Line(1, 2, "tem is slow")])
    assert "if the system is slow" in chunk(doc)[0].text


def test_fuzzy_match_snaps_to_whole_words():
    src = "x\nIn certain fault scenarios, two nodes could both believe that\nthey are the leader."
    s, e, _ = find_quote(
        "In certain fault scenarios two nodes could both believe that they are leader", src
    )
    assert src[s:e].startswith("In certain") and src[s:e].rstrip(".").endswith("leader")


def test_displayed_quote_is_single_line():
    text = "first line of text here\nsecond line of text here"
    lm = "[[0, 1, 1], [24, 1, 2]]"
    ev = verify(
        1,
        "line of text here second line",
        text,
        lm,
        document_id="d",
        filename="f",
        chunk_id="c",
        layout="page_line",
    )
    assert ev and "\n" not in ev.quote and (ev.line_start, ev.line_end) == (1, 2)


def test_bullet_glyph_is_not_a_line(tmp_path):
    d = pymupdf.open()
    p = d.new_page()
    p.insert_text((72, 100), "both believe that", fontsize=11)
    p.insert_text((60, 118), "•", fontsize=11)
    p.insert_text((72, 118), "they are the leader.", fontsize=11)
    d.save(tmp_path / "b.pdf")
    lines = parse(tmp_path / "b.pdf").lines
    assert [ln.text for ln in lines] == ["both believe that", "they are the leader."]
    assert [ln.line for ln in lines] == [1, 2]


def test_alternating_running_headers_removed(tmp_path):
    d = pymupdf.open()
    for i in range(1, 9):
        p = d.new_page()
        header = "BLINK" if i % 2 == 0 else "The Theory of Thin Slices"
        p.insert_text((250, 40), header, fontsize=9)
        p.insert_text((72, 120), f"Body text of page {i} talks about thin slicing.", fontsize=11)
    d.save(tmp_path / "h.pdf")
    texts = [ln.text for ln in clean(parse(tmp_path / "h.pdf")).lines]
    assert "BLINK" not in texts and "The Theory of Thin Slices" not in texts
    assert len(texts) == 8


def test_ocr_digit_fix_only_touches_numbers():
    assert fix_ocr_digits("just under $1o million") == "just under $10 million"
    assert fix_ocr_digits("Millennium Challenge ’o2.") == "Millennium Challenge ’02."
    assert fix_ocr_digits("go home, look out, lol") == "go home, look out, lol"
    assert fix_ocr_digits("in 1999 he was 22") == "in 1999 he was 22"


def test_ocr_junk_filter():
    assert looks_like_text("Some years ago, a young couple came")
    assert not looks_like_text("~ .: ;; | |")
    assert not looks_like_text("a1 b2 c3 d4 ++")


def test_printed_page_labels_inferred_from_page_numbers(tmp_path):
    from app.ingestion.cleaner import infer_page_labels

    # book whose printed numbering starts at PDF page 5 as "1"; one OCR misread (p9 -> 50)
    printed = {5: 1, 6: 2, 7: 3, 8: 4, 9: 50, 10: 6}
    labels = infer_page_labels(printed)
    assert labels[5] == "1" and labels[9] == "5" and labels[10] == "6" and 4 not in labels


def test_location_label_shows_printed_page():
    from app.rag.citations import location_label

    assert location_label("page_line", 229, 40, 229, 44, {"229": "205"}) == (
        "page 229 (printed p. 205), lines 40–44"
    )
    assert location_label("page_line", 3, 5, 3, 5, {}) == "page 3, line 5"


def test_footer_page_numbers_become_labels(tmp_path):
    d = pymupdf.open()
    for i in range(1, 7):
        p = d.new_page()
        p.insert_text((72, 120), f"Body of page {i} with enough words in it.", fontsize=11)
        if i >= 3:
            p.insert_text((300, 810), str(i - 2), fontsize=9)  # printed numbering starts at pdf p3
    d.save(tmp_path / "n.pdf")
    doc = clean(parse(tmp_path / "n.pdf"))
    assert doc.page_labels == {3: "1", 4: "2", 5: "3", 6: "4"}


def test_quote_with_ellipsis_fragments():
    src = (
        "Here was the first direct evidence that a repulsive force permeated the universe, "
        "opposing gravity. Many words in between here. Dark energy is the most prominent thing."
    )
    hit = find_quote(
        "Here was the first direct evidence that a repulsive force permeated the "
        "universe... Dark energy is the most prominent thing",
        src,
    )
    assert (
        hit
        and src[hit[0] : hit[1]].startswith("Here was")
        and src[hit[0] : hit[1]].endswith("thing")
    )
    # fragments out of order are still verbatim proof; an invented fragment is rejected
    hit = find_quote("Dark energy is the most prominent ... Here was the first direct", src)
    assert hit and src[hit[0] : hit[1]].startswith("Here was")
    assert (
        find_quote("Here was the first direct evidence ... aliens built the pyramids", src) is None
    )


def test_index_and_contents_pages_detected():
    from app.rag.chat_service import looks_like_reference_list

    index = "in Millennium Challenge,\ntrust, 9\n102, 106; and spontaneity,\ntwo-officer teams, 233-34\n114, 117; and unpredictability\nVan Riper, Paul, 99-146\nwar games, 101"
    toc = "CONTENTS\n1. The Greatest Story 7\n2. On Earth 21\n3. Let There Be Light 33\n4. Between the Galaxies 45\n5. Dark Matter 57"
    prose = "When Red Team's surprise attack was over, sixteen\nAmerican ships lay at the bottom of the Persian Gulf.\nHad Millennium Challenge been a real war instead of\njust an exercise, twenty thousand American servicemen\nand women would have been killed before their own\narmy had even fired a shot."
    assert looks_like_reference_list(index) and looks_like_reference_list(toc)
    assert not looks_like_reference_list(prose)
