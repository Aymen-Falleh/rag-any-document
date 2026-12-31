from tests.conftest import register
from tests.fixtures_gen import make_pdf


def test_upload_processes_and_indexes(client, tmp_path):
    h = register(client, "dana")
    sid = client.post("/sessions", json={"title": "Book"}, headers=h).json()["id"]
    with open(make_pdf(tmp_path / "book.pdf"), "rb") as f:
        r = client.post(f"/sessions/{sid}/documents", files={"file": ("book.pdf", f)}, headers=h)
    assert r.status_code == 201
    doc = client.get(f"/sessions/{sid}/documents/{r.json()['id']}", headers=h).json()
    assert doc["status"] == "ready" and doc["page_count"] == 4 and doc["layout"] == "page_line"
    uid = client.get("/auth/me", headers=h).json()["id"]
    hits = client.repo.search(user_id=uid, session_id=sid, query="topic3x5")
    assert hits and hits[0].document_id == doc["id"]
    f = client.get(f"/sessions/{sid}/documents/{doc['id']}/file", headers=h)
    assert f.status_code == 200 and f.content[:4] == b"%PDF"


def test_rejects_unsupported_and_empty(client, tmp_path):
    h = register(client, "dana")
    sid = client.post("/sessions", json={}, headers=h).json()["id"]
    r = client.post(f"/sessions/{sid}/documents", files={"file": ("x.exe", b"MZ")}, headers=h)
    assert r.status_code == 415
    r = client.post(f"/sessions/{sid}/documents", files={"file": ("x.txt", b"")}, headers=h)
    assert r.status_code == 400


def test_scanned_pdf_without_text_marks_failed_or_ocr(client, tmp_path):
    from app.ingestion.ocr import tesseract_available
    from tests.fixtures_gen import make_scanned_pdf

    h = register(client, "dana")
    sid = client.post("/sessions", json={}, headers=h).json()["id"]
    with open(make_scanned_pdf(tmp_path / "s.pdf"), "rb") as f:
        r = client.post(f"/sessions/{sid}/documents", files={"file": ("s.pdf", f)}, headers=h)
    doc = client.get(f"/sessions/{sid}/documents/{r.json()['id']}", headers=h).json()
    if tesseract_available():
        assert doc["status"] == "ready" and doc["ocr_pages"] == 1
    else:
        assert doc["status"] == "failed" and "scanned" in doc["error"]


def test_delete_document_removes_vectors(client, tmp_path):
    h = register(client, "dana")
    sid = client.post("/sessions", json={}, headers=h).json()["id"]
    p = tmp_path / "a.txt"
    p.write_text("unique walrus content")
    with open(p, "rb") as f:
        did = client.post(
            f"/sessions/{sid}/documents", files={"file": ("a.txt", f)}, headers=h
        ).json()["id"]
    uid = client.get("/auth/me", headers=h).json()["id"]
    assert client.repo.search(user_id=uid, session_id=sid, query="walrus")
    assert client.delete(f"/sessions/{sid}/documents/{did}", headers=h).status_code == 204
    assert client.repo.search(user_id=uid, session_id=sid, query="walrus") == []


def test_summary_title_uses_upload_name_not_internal_id(client, tmp_path):
    h = register(client, "dana")
    sid = client.post("/sessions", json={}, headers=h).json()["id"]
    p = tmp_path / "my notes.txt"
    p.write_text("some content here")
    with open(p, "rb") as f:
        did = client.post(
            f"/sessions/{sid}/documents", files={"file": ("my notes.txt", f)}, headers=h
        ).json()["id"]
    doc = client.get(f"/sessions/{sid}/documents/{did}", headers=h).json()
    assert doc["summary"].startswith("my notes") and did not in doc["summary"]


def test_first_upload_names_untitled_session(client):
    h = register(client, "erin")
    sid = client.post("/sessions", json={}, headers=h).json()["id"]
    client.post(
        f"/sessions/{sid}/documents",
        files={"file": ("Moby Dick.txt", b"Call me Ishmael.")},
        headers=h,
    )
    assert client.get(f"/sessions/{sid}", headers=h).json()["title"] == "Moby Dick"


def test_progress_reaches_100_and_is_exposed(client, tmp_path):
    h = register(client, "finn")
    sid = client.post("/sessions", json={}, headers=h).json()["id"]
    with open(make_pdf(tmp_path / "b.pdf"), "rb") as f:
        did = client.post(
            f"/sessions/{sid}/documents", files={"file": ("b.pdf", f)}, headers=h
        ).json()["id"]
    doc = client.get(f"/sessions/{sid}/documents/{did}", headers=h).json()
    assert doc["status"] == "ready" and doc["progress"] == 100 and doc["progress_note"] == ""
