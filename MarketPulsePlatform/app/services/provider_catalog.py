"""Provider 카탈로그 — 설정 화면 · /api/providers 가 쓰는 provider 표시 정보.

무엇이 필요한지(credentials)와 무엇을 제공하는지(models)는 core.query.Registry 가 안다.
사람이 읽을 정보(표시 이름 · 설명 · 묶음 · 키 발급 주소 · 호출 한도 · 범위)는 data_sources 행이다 —
새 provider 행은 동기화(services/data_catalog)가 Provider 의 이름 · 설명으로 만들고, 나머지는 관리자가 행을 고친다.
키 입력 칸 이름은 공통 코드 CREDENTIAL_FIELD. 키는 서버에 저장하지 않는다 (운영자 환경 변수 · 로컬 Fetcher).
"""
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from MarketPulsePlatform.app.db.orm import CommonCode, DataSource

OTHER_GROUP = "other"


def credential_fields(credentials: List[str], provider: str, labels: Dict[str, str]) -> List[Dict[str, str]]:
    """키 입력 칸 — key 는 '<provider>_<키>' 이름(fred_api_key), 라벨은 provider 접두사를 뗀 이름의 공통 코드 이름."""
    def label(c: str) -> str:
        bare = c[len(provider) + 1:] if provider and c.startswith(f"{provider}_") else c
        return labels.get(bare, bare.replace("_", " ").title())
    return [{"key": c, "label": label(c)} for c in credentials]


def provider_catalog(registry, db: Session,
                     concepts_by_provider: Optional[Dict[str, List[str]]] = None) -> List[Dict[str, Any]]:
    """등록된 모든 provider 의 카탈로그 (표시 정보 = data_sources 행 · 키 칸 · 모델 · 이 provider 가 구현하는 개념)."""
    concepts_by_provider = concepts_by_provider or {}
    rows = {r.provider: r for r in db.query(DataSource)}
    labels = {c.code: c.name for c in db.query(CommonCode).filter(CommonCode.code_group == "CREDENTIAL_FIELD",
                                                                   CommonCode.use_yn == "Y")}
    out = []
    for prov in sorted(registry.providers(), key=lambda p: p.name):
        name = prov.name
        row = rows.get(name)
        out.append({
            "id": name,
            "name": (row.name if row else None) or name,
            "description": (row.description if row else None) or prov.description,
            "website": prov.website,
            "key_docs": (row.key_docs if row else None) or prov.website,
            "group": (row.grp if row else None) or OTHER_GROUP,
            "rate_limit": row.rate_limit if row else None,
            "data_coverage": row.data_coverage if row else None,
            "requires_key": bool(prov.credentials),
            "credentials": credential_fields(prov.credential_keys, name, labels),
            "models": sorted(prov.fetcher_dict),
            "concepts": concepts_by_provider.get(name, []),
        })
    return out
