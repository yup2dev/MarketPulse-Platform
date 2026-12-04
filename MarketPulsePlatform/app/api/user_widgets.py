"""위젯 설정 — 설정 화면(/settings?tab=widgets)과 위젯 메뉴가 쓴다. 정의는 운영 DB 의 user_widgets 계열 행이 전부다.

    GET    /api/user-widgets/codes      코드값 · 위젯 종류 · 화면 변수 (설정 화면의 선택지)
    GET    /api/user-widgets/catalog    고를 수 있는 (provider, model) — DB 카탈로그 (services/data_catalog, 기동할 때 맞춘다)
    GET    /api/user-widgets/catalog/{provider}/{model}   그 쌍의 파라미터 · 응답 필드
    GET    /api/user-widgets/builtin    기본 제공 위젯 (user_id NULL 행)
    GET    /api/user-widgets/screen-groups   화면 단위 파라미터 그룹 → MpResponse
    GET    /api/user-widgets/prefs      기본 제공 위젯의 내 설정 (기본값과 다른 것만)
    PUT    /api/user-widgets/prefs/{widget_type}   사용 여부 · 내놓을 화면
    GET    /api/user-widgets[?screen=]  내 위젯
    POST   /api/user-widgets            만들기 → 201
    PUT    /api/user-widgets/{id}       부분 수정 (안 보낸 항목은 그대로)
    DELETE /api/user-widgets/{id}       → 204

위젯 종류 목록을 고치는 건 관리자만 — /api/admin/widget-types (api/admin.py).
"""
from typing import Any, List, Optional

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from MarketPulsePlatform.app.db.orm import User
from MarketPulsePlatform.app.deps import get_current_user, get_db
from MarketPulsePlatform.app.services import data_catalog
from MarketPulsePlatform.app.services.user_widget_service import (
    BuiltinWidgetService, ScreenGroupService, UserWidgetError, UserWidgetService, WidgetPrefService, get_codes,
    serialize,
)
from MarketPulsePlatform.core import InvalidParamsError, MpResponse, NotFoundError

router = APIRouter(prefix="/api/user-widgets", tags=["user-widgets"])


class ParamIn(BaseModel):
    param_name: str = Field(..., max_length=100)
    bind_type: str
    param_value: Optional[str] = Field(None, max_length=500)
    var_name: Optional[str] = None


class FieldIn(BaseModel):
    field_name: str = Field(..., max_length=100)
    field_role: str = "COLUMN"
    label: Optional[str] = Field(None, max_length=200)
    format: str = "auto"


class WidgetCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = Field(None, max_length=500)
    group_name: Optional[str] = Field(None, max_length=100)
    provider: str
    model: str
    view_type: str = "table"
    use_yn: str = "Y"
    sort_seq: int = 0
    params: List[ParamIn] = []
    fields: List[FieldIn] = []
    screens: List[str] = []
    origin_widget_id: Optional[str] = Field(None, max_length=50)   # 고쳐 저장한 원본 위젯 (복사)


class WidgetUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=200)
    description: Optional[str] = Field(None, max_length=500)
    group_name: Optional[str] = Field(None, max_length=100)
    provider: Optional[str] = None
    model: Optional[str] = None
    view_type: Optional[str] = None
    use_yn: Optional[str] = None
    sort_seq: Optional[int] = None
    params: Optional[List[ParamIn]] = None
    fields: Optional[List[FieldIn]] = None
    screens: Optional[List[str]] = None


class PrefIn(BaseModel):
    use_yn: Optional[str] = None
    screens: Optional[List[str]] = None


def _bad(exc: UserWidgetError) -> InvalidParamsError:
    return InvalidParamsError(str(exc), status_code=400, code="widget_invalid")


@router.get("/codes")
def codes(_: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    return get_codes(db)


@router.get("/catalog")
def list_catalog(_: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    return {"items": data_catalog.list_catalog(db)}


@router.get("/catalog/{provider}/{model}")
def get_catalog_entry(provider: str, model: str, _: User = Depends(get_current_user),
                      db: Session = Depends(get_db)) -> dict[str, Any]:
    entry = data_catalog.get_entry(db, provider, model)
    if entry is None:
        raise NotFoundError(f"'{provider}/{model}' 은(는) 카탈로그에 없습니다")
    return entry


@router.get("/builtin")
def list_builtin(_: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    return {"widgets": BuiltinWidgetService.list(db)}


@router.get("/screen-groups", summary="화면 단위 파라미터 그룹")
def list_screen_groups(_: User = Depends(get_current_user), db: Session = Depends(get_db)) -> MpResponse:
    """한 화면(+탭)의 위젯들이 같이 따르는 파라미터 (screen · tab · group_code · widget_id · param_name · is_source · is_required)."""
    return MpResponse(results=ScreenGroupService.list(db), provider="registry")


@router.get("/prefs")
def list_prefs(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    return {"prefs": WidgetPrefService.list(db, user.user_id)}


@router.put("/prefs/{widget_type}")
def set_pref(widget_type: str, body: PrefIn, user: User = Depends(get_current_user),
             db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        return WidgetPrefService.set(db, user.user_id, widget_type, body.use_yn, body.screens)
    except UserWidgetError as e:
        raise _bad(e) from None


@router.get("")
def list_widgets(screen: Optional[str] = Query(None, description="화면 경로 — 주면 그 화면에 내놓은 위젯만"),
                 user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    return {"widgets": serialize(db, UserWidgetService.list(db, user.user_id, screen))}


@router.post("", status_code=201)
def create_widget(body: WidgetCreate, user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        w = UserWidgetService.create(db, user.user_id, body.model_dump())
    except UserWidgetError as e:
        raise _bad(e) from None
    return serialize(db, [w])[0]


@router.put("/{widget_id}")
def update_widget(widget_id: str, body: WidgetUpdate, user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        w = UserWidgetService.update(db, user.user_id, widget_id, body.model_dump(exclude_unset=True))
    except UserWidgetError as e:
        raise _bad(e) from None
    if not w:
        raise NotFoundError("Widget not found")
    return serialize(db, [w])[0]


@router.delete("/{widget_id}", status_code=204)
def delete_widget(widget_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Response:
    if not UserWidgetService.delete(db, user.user_id, widget_id):
        raise NotFoundError("Widget not found")
    return Response(status_code=204)
