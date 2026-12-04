"""화면 배치 — 내 것만 · 화면마다 기본 하나 · 보낸 것만 고친다."""


def code(r):
    return r.json()["detail"]["code"]


LAYOUT = [{"i": "w0", "x": 0, "y": 0, "w": 6, "h": 6}]
WIDGETS = [{"id": "w0", "type": "user/us-10y-yield"}]


def test_workspace_crud_and_default(client, login):
    h = login()
    assert code(client.get("/api/workspace", params={"screen": "/macro"})) == "auth_required"
    a = client.post("/api/workspace", json={"screen": "/macro", "name": "A", "layout": LAYOUT, "widgets": WIDGETS,
                                            "is_default": True}, headers=h).json()
    b = client.post("/api/workspace", json={"screen": "/macro", "name": "B"}, headers=h).json()
    client.post("/api/workspace", json={"screen": "/stock", "name": "S", "is_default": True}, headers=h)
    assert [w["name"] for w in client.get("/api/workspace", params={"screen": "/macro"}, headers=h).json()] == ["A", "B"]

    r = client.put(f"/api/workspace/{a['id']}", json={"name": "A2"}, headers=h).json()
    assert r["name"] == "A2" and r["layout"] == LAYOUT and r["widgets"] == WIDGETS        # 안 보낸 것은 그대로

    client.post(f"/api/workspace/{b['id']}/default", headers=h)
    by = {w["name"]: w["is_default"] for w in client.get("/api/workspace", params={"screen": "/macro"}, headers=h).json()}
    assert by == {"A2": False, "B": True}
    assert client.get("/api/workspace", params={"screen": "/stock"}, headers=h).json()[0]["is_default"] is True   # 다른 화면은 그대로

    assert client.delete(f"/api/workspace/{a['id']}", headers=h).status_code == 204
    assert [w["name"] for w in client.get("/api/workspace", params={"screen": "/macro"}, headers=h).json()] == ["B"]


def test_workspaces_are_private(client, login):
    a, b = login("a@example.com"), login("b@example.com")
    ws = client.post("/api/workspace", json={"screen": "/", "name": "mine"}, headers=a).json()
    assert client.get("/api/workspace", params={"screen": "/"}, headers=b).json() == []
    assert code(client.put(f"/api/workspace/{ws['id']}", json={"name": "x"}, headers=b)) == "not_found"
    assert client.delete(f"/api/workspace/{ws['id']}", headers=b).status_code == 404


def test_providers_report_configured(client, monkeypatch):
    monkeypatch.setenv("FRED_API_KEY", "k")
    monkeypatch.delenv("ECOS_API_KEY", raising=False)
    by = {p["id"]: p for p in client.get("/api/providers").json()["providers"]}
    assert by["fred"]["configured"] is True and by["ecos"]["configured"] is False
    assert by["yahoo"]["configured"] is True                                 # 키가 필요 없다
