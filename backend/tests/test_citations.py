"""Answers carry verified proof: exact page + line numbers + verbatim quote."""

import json

from app.rag.citations import find_quote, location_label
from tests.conftest import register
from tests.fixtures_gen import body_line, make_pdf
from tests.helpers import chat, upload


def _answer_with(quote_for_excerpt):
    """Fake LLM: cite the excerpt that contains `needle`, quoting `quote_for_excerpt(text)`."""

    def responder(system, messages, json_mode):
        if not json_mode:
            return "standalone query"
        prompt = messages[-1].content
        blocks = prompt.split("Excerpts:\n\n", 1)[1].split("\n\nQuestion:")[0].split("\n\n---\n\n")
        for b in blocks:
            n = int(b[1 : b.index("]")])
            q = quote_for_excerpt(b)
            if q:
                return json.dumps(
                    {
                        "found": True,
                        "answer": f"Here it is [{n}].",
                        "evidence": [{"n": n, "quote": q}],
                    }
                )
        return json.dumps({"found": False, "answer": "", "evidence": []})

    return responder


def test_pdf_answer_cites_exact_page_and_line(client, tmp_path):
    h = register(client, "reader")
    sid = client.post("/sessions", json={"title": "Book"}, headers=h).json()["id"]
    upload(client, h, sid, make_pdf(tmp_path / "book.pdf"))
    target = body_line(3, 5)
    client.llm.responder = _answer_with(lambda b: target if target in b else None)
    answer, ev, _ = chat(client, h, sid, "topic3x5")
    assert answer.startswith("Here it is [")
    assert len(ev) == 1
    e = ev[0]
    assert (e["page_start"], e["line_start"], e["page_end"], e["line_end"]) == (3, 5, 3, 5)
    assert e["location"] == "page 3, line 5"
    assert e["quote"] == target and e["filename"] == "book.pdf"
    assert "\n" not in e["quote"]
    assert e["boxes"] and e["boxes"][0][0] == 3


def test_multi_line_quote_reports_line_range(client, tmp_path):
    h = register(client, "reader")
    sid = client.post("/sessions", json={"title": "Book"}, headers=h).json()["id"]
    upload(client, h, sid, make_pdf(tmp_path / "book.pdf"))
    quote = body_line(2, 3) + " " + body_line(2, 4)
    client.llm.responder = _answer_with(
        lambda b: quote if body_line(2, 3) in b and body_line(2, 4) in b else None
    )
    _, ev, _ = chat(client, h, sid, "topic2x3 topic2x4")
    assert ev[0]["location"] == "page 2, lines 3–4"


def test_fabricated_quote_is_rejected(client, tmp_path):
    h = register(client, "reader")
    sid = client.post("/sessions", json={"title": "Book"}, headers=h).json()["id"]
    upload(client, h, sid, make_pdf(tmp_path / "book.pdf"))
    client.llm.responder = _answer_with(lambda b: "The author was born on Mars in 1802.")
    answer, ev, _ = chat(client, h, sid, "where was the author born")
    assert ev == []
    assert "couldn't find" in answer


def test_paraphrased_quote_fuzzy_matched_but_source_text_shown(client, tmp_path):
    h = register(client, "reader")
    sid = client.post("/sessions", json={"title": "Book"}, headers=h).json()["id"]
    upload(client, h, sid, make_pdf(tmp_path / "book.pdf"))
    target = body_line(4, 2)
    sloppy = target.replace("body line", "body  line").upper()  # whitespace/case differences
    client.llm.responder = _answer_with(lambda b: sloppy if target in b else None)
    _, ev, _ = chat(client, h, sid, "topic4x2")
    assert ev and ev[0]["quote"] == target and ev[0]["location"] == "page 4, line 2"


def test_text_file_uses_real_line_numbers(client, tmp_path):
    h = register(client, "reader")
    sid = client.post("/sessions", json={"title": "Notes"}, headers=h).json()["id"]
    p = tmp_path / "notes.txt"
    p.write_text("intro\n\nThe launch date is 12 March 2027.\nmore text\n")
    upload(client, h, sid, p)
    client.llm.responder = _answer_with(
        lambda b: "launch date is 12 March 2027" if "launch" in b else None
    )
    _, ev, _ = chat(client, h, sid, "launch date")
    assert ev[0]["location"] == "line 3"


def test_find_quote_and_labels():
    assert find_quote("too short", "x") is None
    src = "Alpha “quoted” text — with dash."
    s, e, score = find_quote('alpha "quoted" text - with', src)
    assert src[s:e].startswith("Alpha") and score == 100.0
    assert location_label("page_line", 4, 40, 5, 2) == "page 4 line 40 – page 5 line 2"
    assert location_label("chapter_paragraph", 3, 12, 3, 12) == "chapter 3, paragraph 12"
    assert location_label("paragraph", 1, 2, 1, 4) == "paragraphs 2–4"
