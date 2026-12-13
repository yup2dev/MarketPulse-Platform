"""웹 API — 게이트웨이 · provider 목록 · 스키마 · command · 오류 응답."""
from MarketPulsePlatform.app import deps


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_providers_catalog(client, reference):
    res = client.get("/api/providers").json()
    body = {p["id"]: p for p in res["providers"]}
    assert res["total_providers"] == len(body) and set(res["groups"]) >= {"macro", "stock", "quant"}
    assert sorted(body) == ["alphavantage", "bls", "dart", "db", "ecos", "eia", "fmp", "fred", "kis", "kosis", "krx", "marketpulse", "nasdaq", "nasdaqtrader", "oecd", "polygon", "quantlib", "sec", "social", "tiingo", "wsj", "yahoo"]
    fred = body["fred"]
    assert (fred["name"], fred["website"], fred["credentials"]) == (
        "FRED", "https://fred.stlouisfed.org", [{"key": "fred_api_key", "label": "API Key"}])
    assert {"FredSeries", "YieldCurve", "ConsumerPriceIndex", "EconomicRegime"} <= set(fred["models"]) == set(fred["categories"])
    assert set(fred["targets"].values()) == {"server"}
    assert set(body["yahoo"]["targets"].values()) == {"local"} and {"EquityHistorical", "EquityQuote", "IncomeStatement"} <= set(body["yahoo"]["models"])
    assert set(body["db"]["targets"].values()) == {"db"}
    assert [c["key"] for c in body["kis"]["credentials"]] == ["kis_appkey", "kis_appsecret", "kis_env"]


def test_schema(client):
    body = client.get("/api/data/fred/FredSeries/schema").json()
    params = {p["name"]: p for p in body["params"]}
    assert params["symbol"]["required"] is True and body["accepts_symbol"] is True and body["target"] == "server"
    assert [f["name"] for f in body["fields"]] == ["date", "symbol", "value", "name", "unit"]   # 세로형 — 칸이 고정


def test_gateway_with_operator_key(client, monkeypatch):
    monkeypatch.setenv("FRED_API_KEY", "operator")
    body = client.get("/api/data/fred/FredSeries", params={"symbol": "DGS10"}).json()
    assert body["provider"] == "fred"
    assert body["results"] == [{"date": "2026-11-02", "symbol": "DGS10", "value": 4.1, "name": "DGS10 title", "unit": "Percent"}]
    assert body["extra"]["metadata"]["DGS10"]["units"] == "Percent"
    assert set(body) == {"id", "results", "provider", "warnings", "chart", "extra"}


def test_gateway_with_user_key(client, fake_fred, no_env_key, login):
    headers = login()
    user_id = client.get("/api/auth/me", headers=headers).json()["user_id"]
    deps.user_keys.set(user_id, "fred_api_key", "mine")
    r = client.get("/api/data/fred/FredSeries", params={"symbol": "DGS10"}, headers=headers)
    assert r.status_code == 200 and "api_key=mine" in fake_fred[-1]
    # X-User-Id 헤더는 더 이상 사용자를 정하지 않는다 — 토큰만
    r = client.get("/api/data/fred/FredSeries", params={"symbol": "DGS10"}, headers={"X-User-Id": user_id})
    assert r.status_code == 424


def test_gateway_missing_key_is_424(client, no_env_key):
    r = client.get("/api/data/fred/FredSeries", params={"symbol": "DGS10"})
    assert r.status_code == 424
    assert r.json()["detail"]["code"] == "missing_key"
    assert r.json()["detail"]["missing"] == ["fred_api_key"]


def test_gateway_unknown_model_is_404(client):
    assert client.get("/api/data/fred/Nope").status_code == 404

