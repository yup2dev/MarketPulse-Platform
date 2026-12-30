"""Provider — 데이터 소스 하나의 정의 (이름 · 키 · 캐시 기본값 · 모델별 fetcher)."""
from dataclasses import dataclass, field
from typing import Optional

from MarketPulsePlatform.core.abstract.fetcher import Fetcher


@dataclass(frozen=True)
class Provider:
    name: str
    description: str = ""
    website: str = ""
    #: 키 이름의 뒷부분 — 실제 키는 "<name>_<credential>" (예: fred + api_key → fred_api_key)
    credentials: list[str] = field(default_factory=list)
    #: 모델 이름 → fetcher 클래스
    fetcher_dict: dict[str, type[Fetcher]] = field(default_factory=dict)
    #: 모델 결과를 캐시해도 되는 기본 시간(초) — fetcher.cache_ttl 이 있으면 그것이 이긴다.
    #: 선언만으로는 캐시하지 않는다. 운영 설정(CACHE_PROVIDERS)에서 허용한 provider 만 캐시한다.
    cache_ttl: Optional[int] = None
    #: 앱이 내보내지 않는 이유 (약관 등) — 적으면 /api/data 경로 · provider 목록 · Copilot 에서 모두 빠진다. 수집 코드는 쓸 수 있다
    closed: str = ""

    def __post_init__(self) -> None:
        for model, fetcher in self.fetcher_dict.items():
            if not (isinstance(fetcher, type) and issubclass(fetcher, Fetcher)):
                raise TypeError(f"{self.name}.{model}: Fetcher 클래스가 아닙니다 ({fetcher!r})")

    @property
    def credential_keys(self) -> list[str]:
        return [f"{self.name}_{c}" for c in self.credentials]
