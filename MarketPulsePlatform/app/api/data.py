"""데이터 경로 — 등록된 모델마다 저절로 생긴다. 손으로 선언하지 않는다.

  GET /api/providers                          provider 카탈로그 — 표시 정보(data_sources 행) · 키 칸 · 모델 · configured(운영자 키가 다 있는지)
  GET /api/data/{provider}/{모델}?...          조회 → MpResponse. 모델 이름 = fetcher_dict 에 등록한 이름 그대로 (FredSeries · EcosSeries …)
                                              가공용 Data(process_models)는 원본을 주는 provider 마다 (/api/data/yahoo/PricePerformance)
                                              앱이 뜰 때 Registry 를 훑어 경로마다 그 모델의 파라미터를 /docs 에 싣는다
                                              위젯 게이트: (provider, 모델) 이 DB 위젯 행에 있어야 — services/widget_sources
                                              period → 날짜 · 모르는 파라미터는 뺀다 · 날짜 행은 최신이 위로 (services/gateway)
  GET /api/data/{provider}/{모델}/schema       파라미터 폼 스펙 + 응답 필드 (services/model_schema — 위젯 만들기 화면)

새 모델은 provider 의 fetcher_dict 에 등록하면 끝이다 — 라우터 파일을 고치지 않는다.
키는 서버에 사용자별로 두지 않는다 — configured 는 운영자 환경 변수 기준이다.
"""
from typing import Any, Optional

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from MarketPulsePlatform.app.deps import credential_store, get_context, get_db, get_registry, get_user_id
from MarketPulsePlatform.app.services.gateway import filter_dated_rows, normalize_params
from MarketPulsePlatform.app.services.model_schema import model_schema as schema_of
from MarketPulsePlatform.app.services.provider_catalog import provider_catalog
from MarketPulsePlatform.core.common import NotFoundError
from MarketPulsePlatform.core.query import CommandContext

router = APIRouter(prefix="/api", tags=["data"])

@router.get("/providers")
def list_providers(user_id: Optional[str] = Depends(get_user_id), db: Session = Depends(get_db)) -> dict[str, Any]:
    registry = get_registry()
    out = []
    for p in provider_catalog(registry, db):
        keys = registry.get(p["id"]).credential_keys
        p["configured"] = len(credential_store.get(keys, user_id)) == len(keys)
        p["categories"] = p["models"]              # 위젯 provider 셀렉터는 categories(=모델 이름)로 지원 여부를 본다
        p["category_count"] = len(p["models"])
        p["targets"] = {m: str(f.target) for m, f in sorted(registry.get(p["id"]).fetcher_dict.items())}
        out.append(p)
    groups: dict[str, list[dict[str, Any]]] = {}
    for p in out:
        groups.setdefault(p["group"], []).append(p)
    return {
        "total_providers": len(out),
        "total_categories": len({m for p in out for m in p["models"]}),
        "providers": out,
        "groups": groups,
    }


@router.get("/data/{provider}/{model}/schema")
def model_schema(provider: str, model: str) -> dict[str, Any]:
    fetcher = get_registry().fetcher(provider, model)
    return {**schema_of(fetcher), "target": str(fetcher.target)}


async def run_model(provider: str, model: str, request: Request, ctx: CommandContext) -> dict[str, Any]:
    """등록 모델 또는 가공용 Data 하나를 조회한다 — 위젯이 늘 붙이는 파라미터(symbol · ticker · period · 화면 변수)는 받아 준다."""
    return await run_query(provider, model, dict(request.query_params), ctx)


async def run_query(provider: str, model: str, raw: dict[str, Any], ctx: CommandContext) -> dict[str, Any]:
    """run_model 의 몸통 — 쿼리 문자열 대신 dict 를 받는다 (Copilot 도구도 이 길로 부른다)."""
    registry = get_registry()
    process, source = None, model
    if model not in registry.get(provider).fetcher_dict:
        process, source = registry.process_source(provider, model)       # 없으면 404 not_found
    fetcher = registry.fetcher(provider, source)
    await ctx.check(provider, model, fetcher.target)
    params, (start, end), dropped = normalize_params(fetcher, raw)
    if process is None:
        res = await ctx.executor.execute(provider, model, params, ctx.credentials, user_id=ctx.user_id)
    else:
        res = await ctx.executor.execute_process(process, provider, source, params, ctx.credentials, user_id=ctx.user_id)
    body = res.model_dump(mode="json")
    body["results"] = filter_dated_rows(body["results"], start, end)
    if dropped:
        body["extra"]["ignored_params"] = dropped
    return body


def _query_parameters(query: type) -> list[dict[str, Any]]:
    """QueryParams → OpenAPI 쿼리 파라미터 (문서용 — 받기는 run_model 이 너그럽게 한다)."""
    schema = query.model_json_schema()
    required = set(schema.get("required", []))
    out = []
    for name, prop in schema.get("properties", {}).items():
        if "$ref" in prop or "allOf" in prop:
            prop = {"type": "string", **{k: v for k, v in prop.items() if k in ("description", "default")}}
        out.append({"name": name, "in": "query", "required": name in required,
                    "description": prop.get("description"), "schema": prop})
    return out


def _add_route(provider: str, model: str, fetcher: type, summary: str) -> None:
    async def endpoint(request: Request, ctx: CommandContext = Depends(get_context)) -> dict[str, Any]:
        return await run_model(provider, model, request, ctx)

    router.add_api_route(f"/data/{provider}/{model}", endpoint, methods=["GET"], name=f"{provider}.{model}",
                         summary=summary, tags=[f"data · {provider}"],
                         openapi_extra={"parameters": _query_parameters(fetcher.query_type())})


def _register_models() -> None:
    """앱이 뜰 때 한 번 — 등록된 (provider, 모델) · (provider, 가공) 마다 경로를 붙인다."""
    registry = get_registry()
    for provider, model, fetcher in registry.models():
        _add_route(provider, model, fetcher, ((fetcher.__doc__ or model).strip().splitlines() or [model])[0])
    for name, process in registry.processes().items():
        for p in registry.providers():
            try:
                _, source = registry.process_source(p.name, name)
            except NotFoundError:
                continue
            _add_route(p.name, name, p.fetcher_dict[source], ((process.__doc__ or name).strip().splitlines() or [name])[0])


_register_models()


@router.get("/data/{provider}/{model}", include_in_schema=False)
async def query_data(provider: str, model: str, request: Request, ctx: CommandContext = Depends(get_context)) -> dict[str, Any]:
    """위 목록에 없는 이름 — 없는 provider · 모델이면 404 (테스트가 레지스트리를 바꿨을 때도 여기로 온다)."""
    return await run_model(provider, model, request, ctx)
