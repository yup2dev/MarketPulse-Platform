"""공통 — 오류 본문 · 경고 수집 · 키 저장소."""
import asyncio

from MarketPulsePlatform.core import (
    ChainedCredentialStore, EnvCredentialStore, MemoryCredentialStore, MissingCredentialError, MpError,
    add_warning, collect_warnings,
)


def test_error_body_and_status():
    err = MpError("나쁨", status_code=418, field="x")
    assert err.status_code == 418 and err.to_body() == {"code": "bad_request", "message": "나쁨", "field": "x"}
    missing = MissingCredentialError("fred", ["fred_api_key"])
    assert missing.status_code == 424 and missing.code == "missing_key" and missing.detail["missing"] == ["fred_api_key"]


def test_warnings_only_inside_block():
    add_warning("밖")  # 요청 밖 — 로그로만 남고 터지지 않는다
    with collect_warnings() as bucket:
        add_warning("안")
    assert [w.message for w in bucket] == ["안"]


def test_warnings_from_worker_thread():
    async def run():
        with collect_warnings() as bucket:
            await asyncio.to_thread(add_warning, "스레드")
        return bucket

    assert [w.message for w in asyncio.run(run())] == ["스레드"]


def test_credential_chain_user_key_wins(monkeypatch):
    monkeypatch.setenv("FRED_API_KEY", "operator")
    users = MemoryCredentialStore()
    store = ChainedCredentialStore(users, EnvCredentialStore())
    assert store.get(["fred_api_key"], "u1") == {"fred_api_key": "operator"}
    users.set("u1", "fred_api_key", "mine")
    assert store.get(["fred_api_key"], "u1") == {"fred_api_key": "mine"}
    assert store.get(["fred_api_key"], "u2") == {"fred_api_key": "operator"}
