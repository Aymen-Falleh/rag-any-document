"""Context isolation between users, sessions and documents (the core guarantee)."""

import re

from tests.conftest import register
from tests.helpers import chat, excerpts_in_prompt, upload


def _txt(tmp_path, name, body):
    p = tmp_path / name
    p.write_text(body)
    return p


def _setup(client, tmp_path):
    a = register(client, "alice")
    client.cookies.clear()
    b = register(client, "bob")
    client.cookies.clear()
    sa1 = client.post("/sessions", json={"title": "A1"}, headers=a).json()["id"]
    sa2 = client.post("/sessions", json={"title": "A2"}, headers=a).json()["id"]
    sb1 = client.post("/sessions", json={"title": "B1"}, headers=b).json()["id"]
    d1 = upload(
        client,
        a,
        sa1,
        _txt(
            tmp_path,
            "solar.txt",
            "Solar panels convert sunlight into electricity.\nThe secret codeword for alice one is ZEBRA.",
        ),
    )
    d2 = upload(
        client,
        a,
        sa2,
        _txt(
            tmp_path,
            "ocean.txt",
            "Ocean tides are caused by the moon.\nThe secret codeword for alice two is MANGO.",
        ),
    )
    d3 = upload(
        client,
        b,
        sb1,
        _txt(
            tmp_path, "bob.txt", "Bob's notes on volcanoes.\nThe secret codeword for bob is KIWI."
        ),
    )
    return a, b, (sa1, sa2, sb1), (d1, d2, d3)


def test_cross_user_routes_return_404(client, tmp_path):
    a, b, (sa1, _, _), (d1, _, _) = _setup(client, tmp_path)
    paths = [
        ("get", f"/sessions/{sa1}"),
        ("get", f"/sessions/{sa1}/documents"),
        ("get", f"/sessions/{sa1}/documents/{d1['id']}"),
        ("get", f"/sessions/{sa1}/documents/{d1['id']}/file"),
        ("delete", f"/sessions/{sa1}/documents/{d1['id']}"),
        ("get", f"/sessions/{sa1}/messages"),
    ]
    for method, path in paths:
        assert client.request(method, path, headers=b).status_code == 404, path
    r = client.post(f"/sessions/{sa1}/chat", json={"message": "codeword?"}, headers=b)
    assert r.status_code == 404
    with open(tmp_path / "solar.txt", "rb") as f:
        r = client.post(f"/sessions/{sa1}/documents", files={"file": ("x.txt", f)}, headers=b)
    assert r.status_code == 404
    # alice's data untouched
    assert client.get(f"/sessions/{sa1}/documents", headers=a).json()[0]["id"] == d1["id"]


def test_retrieval_is_scoped_to_session_even_for_exact_matches(client, tmp_path):
    a, _, (sa1, _, _), (d1, _, _) = _setup(client, tmp_path)
    # the query matches ONLY other sessions' text (alice's 2nd session and bob's)
    hits = client.repo.search(
        user_id=_uid(client, a), session_id=sa1, query="ocean tides moon MANGO KIWI volcanoes"
    )
    assert {h.document_id for h in hits} == {d1["id"]}
    chat(client, a, sa1, "What is the secret codeword MANGO KIWI ocean volcanoes?")
    excerpts = excerpts_in_prompt(client.llm.calls[-1]).split("Question:")[0]
    assert "ZEBRA" in excerpts
    assert "MANGO" not in excerpts and "KIWI" not in excerpts


def test_vector_repo_requires_tenant(client):
    import pytest

    with pytest.raises(ValueError):
        client.repo.search(user_id="", session_id="x", query="q")


def test_history_does_not_leak_between_sessions(client, tmp_path):
    a, _, (sa1, sa2, _), _ = _setup(client, tmp_path)
    chat(client, a, sa1, "Tell me about PINEAPPLE-UNIQUE-TOKEN solar panels")
    client.llm.calls.clear()
    chat(client, a, sa2, "What causes tides?")
    for call in client.llm.calls:
        text = call["system"] + " ".join(m.content for m in call["messages"])
        assert "PINEAPPLE-UNIQUE-TOKEN" not in text


def test_document_filter_cannot_reach_other_sessions(client, tmp_path):
    a, _, (sa1, _, _), (_, d2, d3) = _setup(client, tmp_path)
    chat(client, a, sa1, "codeword", document_ids=[d2["id"], d3["id"]])
    prompt = excerpts_in_prompt(client.llm.calls[-1]).split("Question:")[0]
    assert "MANGO" not in prompt and "KIWI" not in prompt


def test_delete_session_purges_vectors_rows_and_files(client, tmp_path):
    from app.config import get_settings

    a, _, (sa1, sa2, _), _ = _setup(client, tmp_path)
    uid = _uid(client, a)
    folder = get_settings().uploads_dir / uid / sa1
    assert any(folder.iterdir())
    assert client.delete(f"/sessions/{sa1}", headers=a).status_code == 204
    assert not folder.exists()
    assert client.repo.search(user_id=uid, session_id=sa1, query="solar ZEBRA") == []
    assert client.repo.search(user_id=uid, session_id=sa2, query="ocean MANGO") != []


def _uid(client, headers):
    return client.get("/auth/me", headers=headers).json()["id"]


def test_no_markers_without_evidence(client, tmp_path):
    a, _, (sa1, _, _), _ = _setup(client, tmp_path)
    client.llm.responder = lambda s, m, j: (
        '{"found": true, "answer": "It is X [1]", "evidence": []}' if j else "q"
    )
    answer, evidence, _ = chat(client, a, sa1, "codeword?")
    assert evidence == [] and not re.search(r"\[\d\]", answer)


def test_planner_queries_stay_inside_the_session(client, tmp_path):
    a, _, (sa1, _, _), _ = _setup(client, tmp_path)

    def planner(system, messages, json_mode):
        if '"queries"' in system:  # planner tries to search for another session's content
            return '{"question": "codeword?", "queries": ["MANGO ocean tides", "KIWI volcanoes"]}'
        return '{"found": false, "answer": "", "evidence": []}'

    client.llm.responder = planner
    chat(client, a, sa1, "codeword?")
    excerpts = excerpts_in_prompt(client.llm.calls[-1]).split("Question:")[0]
    assert "MANGO" not in excerpts and "KIWI" not in excerpts
