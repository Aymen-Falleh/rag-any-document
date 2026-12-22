def test_register_login_me(client):
    r = client.post("/auth/register", json={"username": "carol", "password": "password123"})
    assert r.status_code == 201
    assert client.get("/auth/me").json()["username"] == "carol"
    client.cookies.clear()
    assert client.get("/auth/me").status_code == 401
    r = client.post("/auth/login", json={"username": "carol", "password": "wrong-pass"})
    assert r.status_code == 401
    r = client.post("/auth/login", json={"username": "carol", "password": "password123"})
    assert r.status_code == 200
    assert (
        client.post("/auth/register", json={"username": "carol", "password": "x" * 8}).status_code
        == 409
    )


def test_sessions_crud(client, two_users):
    a, _ = two_users
    s = client.post("/sessions", json={"title": "Book"}, headers=a).json()
    assert client.get("/sessions", headers=a).json()[0]["id"] == s["id"]
    r = client.patch(f"/sessions/{s['id']}", json={"title": "Renamed"}, headers=a)
    assert r.json()["title"] == "Renamed"
    assert client.delete(f"/sessions/{s['id']}", headers=a).status_code == 204
    assert client.get(f"/sessions/{s['id']}", headers=a).status_code == 404


def test_other_user_cannot_see_or_touch_session(client, two_users):
    a, b = two_users
    s = client.post("/sessions", json={"title": "Alice private"}, headers=a).json()
    assert client.get("/sessions", headers=b).json() == []
    for method, body in [("get", None), ("patch", {"title": "x"}), ("delete", None)]:
        r = client.request(method, f"/sessions/{s['id']}", json=body, headers=b)
        assert r.status_code == 404, method  # 404 not 403: no probing
    assert client.get(f"/sessions/{s['id']}", headers=a).status_code == 200


def test_requires_auth(client):
    assert client.get("/sessions").status_code == 401
    assert (
        client.post("/sessions", json={}, headers={"Authorization": "Bearer junk"}).status_code
        == 401
    )
