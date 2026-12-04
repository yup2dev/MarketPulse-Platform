"""키 저장소 — 요청마다 "이 사용자가 쓸 수 있는 키" 를 모은다.

키 이름 규칙: "<provider>_<credential>" (예: fred_api_key). 환경 변수는 그 대문자 (FRED_API_KEY).
여러 저장소를 이어 붙이면 앞의 것이 우선한다 — 보통 (사용자 키, 운영자 키) 순서.
"""
import os
from typing import Iterable, Optional, Protocol

from MarketPulsePlatform.core.common.errors import MissingCredentialError


def require_keys(credentials: Optional[dict[str, str]], provider: str, *names: str) -> list[str]:
    """fetcher 안에서 키 꺼내기 — 이름은 뒷부분만 (provider="kis", "appkey" → kis_appkey). 없으면 424 (없는 것 전부).

    키는 실행기가 넘긴 credentials 에서만 읽는다 (사용자 키 → 운영자 환경 변수 순으로 이미 모여 있다).
    """
    names = names or ("api_key",)
    full = [f"{provider}_{n}" for n in names]
    missing = [k for k in full if not (credentials or {}).get(k)]
    if missing:
        raise MissingCredentialError(provider, missing)
    return [credentials[k] for k in full]  # type: ignore[index]


def require_key(credentials: Optional[dict[str, str]], provider: str, name: str = "api_key") -> str:
    """키 하나 — require_keys 의 한 개짜리."""
    return require_keys(credentials, provider, name)[0]


class CredentialStore(Protocol):
    def get(self, keys: Iterable[str], user_id: Optional[str] = None) -> dict[str, str]:
        """keys 중 가진 것만 {키: 값} 으로 돌려준다."""
        ...


class EnvCredentialStore:
    """운영자 키 — 환경 변수에서 읽는다."""

    def get(self, keys: Iterable[str], user_id: Optional[str] = None) -> dict[str, str]:
        return {k: v for k in keys if (v := os.environ.get(k.upper()))}


class MemoryCredentialStore:
    """사용자별 키 — 메모리 (개발 · 테스트용. 운영에서는 DB 저장소로 바꾼다)."""

    def __init__(self) -> None:
        self._by_user: dict[str, dict[str, str]] = {}

    def set(self, user_id: str, key: str, value: str) -> None:
        self._by_user.setdefault(user_id, {})[key] = value

    def get(self, keys: Iterable[str], user_id: Optional[str] = None) -> dict[str, str]:
        mine = self._by_user.get(user_id or "", {})
        return {k: mine[k] for k in keys if mine.get(k)}


class ChainedCredentialStore:
    """여러 저장소를 차례로 본다 — 앞의 저장소 값이 이긴다."""

    def __init__(self, *stores: CredentialStore) -> None:
        self.stores = stores

    def get(self, keys: Iterable[str], user_id: Optional[str] = None) -> dict[str, str]:
        keys = list(keys)
        found: dict[str, str] = {}
        for store in reversed(self.stores):
            found.update(store.get(keys, user_id))
        return found
