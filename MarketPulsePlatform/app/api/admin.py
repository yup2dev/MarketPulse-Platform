"""운영(관리자) — 쓰기 작업만 둔다. 읽기(운영 모니터링)는 marketpulse provider 의 모델이다 (/api/data/marketpulse/…).

    POST   /api/admin/widget-types                      위젯 종류 추가 (설정 화면 '보여 줄 위젯' 목록)
    PUT    /api/admin/widget-types/{type_code}          이름 · 그리는 방식 · 사용 여부 · 순서
    DELETE /api/admin/widget-types/{type_code}          쓰는 위젯이 있으면 409
    PUT    /api/admin/widget-layout                     화면 · 탭의 기본 배치 (대시보드 밖 화면은 이 배치로 고정)
    POST   /api/admin/data-catalog/sync                 데이터 카탈로그를 Fetcher 등록 정보와 다시 맞춤
    GET    /api/admin/data-catalog/broken-widgets       빠진 API · 필드 · 파라미터를 쓰는 위젯
    DELETE /api/admin/cache/{prefix}                    캐시 키 접두사 단위로 비운다 (Redis 를 쓸 때만)

라우터 전체가 관리자(users.role = 'admin') 전용이다.
"""
from typing import Any, Optional

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from MarketPulsePlatform.app.deps import get_db, get_executor, get_registry, require_admin
from MarketPulsePlatform.app.services import data_catalog
from MarketPulsePlatform.app.services.user_widget_service import (
    BuiltinWidgetService, UserWidgetError, WidgetTypeInUse, WidgetTypeService, renderer_kinds,
)
from MarketPulsePlatform.app.services.widget_sources import invalidate
from MarketPulsePlatform.core import InvalidParamsError, MpError, NotFoundError

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])


class WidgetTypeCreate(BaseModel):
    type_code: str = Field(..., max_length=30)
    name: str = Field(..., max_length=100)
    renderer: str
    use_yn: str = "Y"
    sort_seq: Optional[int] = None


class WidgetTypeUpdate(BaseModel):
    name: Optional[str] = Field(None, max_length=100)
    renderer: Optional[str] = None
    use_yn: Optional[str] = None
    sort_seq: Optional[int] = None


class LayoutItem(BaseModel):
    widget_id: str = Field(..., max_length=50)
    x: int = Field(..., ge=0, le=24)
    y: int = Field(..., ge=0)
    w: int = Field(..., ge=1, le=24)
    h: int = Field(..., ge=1)


class WidgetLayout(BaseModel):
    screen: str = Field(..., max_length=50)
    tab: str = Field("", max_length=50)
    widgets: list[LayoutItem]


def _bad(exc: UserWidgetError) -> InvalidParamsError:
    return InvalidParamsError(str(exc), status_code=400, code="widget_type_invalid")


@router.post("/widget-types", status_code=201, summary="위젯 종류 추가")
def create_widget_type(body: WidgetTypeCreate, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        return WidgetTypeService.to_code(WidgetTypeService.create(db, body.model_dump()), renderer_kinds(db))
    except UserWidgetError as e:
        raise _bad(e) from None


@router.put("/widget-types/{type_code}", summary="위젯 종류 수정")
def update_widget_type(type_code: str, body: WidgetTypeUpdate, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        t = WidgetTypeService.update(db, type_code, body.model_dump(exclude_unset=True))
    except UserWidgetError as e:
        raise _bad(e) from None
    if not t:
        raise NotFoundError("Widget type not found")
    return WidgetTypeService.to_code(t, renderer_kinds(db))


@router.delete("/widget-types/{type_code}", status_code=204, summary="위젯 종류 삭제")
def delete_widget_type(type_code: str, db: Session = Depends(get_db)) -> Response:
    try:
        found = WidgetTypeService.delete(db, type_code)
    except WidgetTypeInUse as e:
        raise MpError(str(e), status_code=409, code="widget_type_in_use") from None
    if not found:
        raise NotFoundError("Widget type not found")
    return Response(status_code=204)


@router.put("/widget-layout", summary="화면 기본 배치 저장")
def set_widget_layout(body: WidgetLayout, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        return BuiltinWidgetService.set_layout(db, body.screen, body.tab, [w.model_dump() for w in body.widgets])
    except UserWidgetError as e:
        raise InvalidParamsError(str(e), status_code=400, code="widget_layout_invalid") from None


@router.post("/data-catalog/sync", summary="데이터 카탈로그 동기화")
def sync_data_catalog(db: Session = Depends(get_db)) -> dict[str, Any]:
    summary = data_catalog.sync_catalog(db, get_registry())
    invalidate()                      # 위젯 게이트가 본 출처가 바뀌었을 수 있다
    return summary


@router.get("/data-catalog/broken-widgets", summary="깨진 위젯 점검")
def broken_widgets(db: Session = Depends(get_db)) -> dict[str, Any]:
    return data_catalog.find_broken_widgets(db, get_registry())


@router.delete("/cache/{prefix}", summary="캐시 비우기 (키 접두사)")
async def cache_invalidate(prefix: str) -> dict[str, Any]:
    count = await get_executor().cache.invalidate_prefix(prefix)
    return {"invalidated": count, "prefix": prefix}
