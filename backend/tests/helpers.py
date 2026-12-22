import json


def upload(client, headers, session_id, path):
    with open(path, "rb") as f:
        r = client.post(
            f"/sessions/{session_id}/documents", files={"file": (path.name, f)}, headers=headers
        )
    assert r.status_code == 201, r.text
    doc = client.get(f"/sessions/{session_id}/documents/{r.json()['id']}", headers=headers).json()
    assert doc["status"] == "ready", doc
    return doc


def chat(client, headers, session_id, message, **extra):
    r = client.post(
        f"/sessions/{session_id}/chat", json={"message": message, **extra}, headers=headers
    )
    assert r.status_code == 200, r.text
    events = []
    for block in r.text.strip().split("\n\n"):
        data = next(line[6:] for line in block.splitlines() if line.startswith("data: "))
        events.append(json.loads(data))
    answer = "".join(e["text"] for e in events if e["type"] == "token")
    evidence = next((e["items"] for e in events if e["type"] == "evidence"), [])
    return answer, evidence, events


def excerpts_in_prompt(call) -> str:
    return call["messages"][-1].content
