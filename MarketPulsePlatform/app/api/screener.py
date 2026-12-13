"""종목 스크리너 — 조건으로 종목 고르기 · 기본 조건(프리셋) · 내 조건 저장. /api/screener

  POST   /screen                {filters, limit}   조건으로 거르기 (db EquityScreener 를 그대로 부른다)
  GET    /presets               기본 조건 — quant_factor_catalog 의 category='screen' 행 (params = 조건 JSON)
  POST   /presets/{key}/run?limit=
  GET    /sectors               고를 수 있는 섹터 (종목 마스터 · 프로필)
  GET    /fields                거를 수 있는 칸 · 정렬 칸 (화면 폼)
  GET    /saved                 내 조건
  POST   /save                  {name, description?, filters}
  PUT    /saved/{id}            {name?, description?, filters?}
  POST   /saved/{id}/run?limit=
  DELETE /saved/{id}

조건(filters) = db EquityScreener 의 파라미터 그대로: market(domestic · overseas) · sector · exchange · sort_by · ascending ·
<칸>_min · <칸>_max (칸: price · change_1d · return_1w … return_1y · trade_value · market_cap · pe_ratio · roe …).
모르는 키는 버린다. 값은 마지막 적재일 기준이다.
"""
import json
import uuid
from datetime import datetime
from typing import Any, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from MarketPulsePlatform.app.auth import ConflictError
from MarketPulsePlatform.app.db.orm import QuantFactorCatalog, SavedScreener, User
from MarketPulsePlatform.app.deps import get_current_user, get_data_db, get_db, get_executor
from MarketPulsePlatform.core.common import MpError, MpResponse, NotFoundError
from MarketPulsePlatform.providers.models.db.utils.helpers import RANGE_FIELDS, SCREENER_SORTS
from MarketPulsePlatform.providers.models.db.utils.schema import MBS_IN_STBD_MST

router = APIRouter(prefix="/api/screener", tags=["screener"])

PROVIDER = "screener"
PRESET_CATEGORY = "screen"
MAX_SAVED = 30
MAX_LIMIT = 500
SCALARS = {"market", "sector", "industry", "exchange", "sort_by", "ascending"}
FIELDS = [
    {"field": "price", "label": "종가", "unit": "통화"},
    {"field": "change_1d", "label": "1일 등락률", "unit": "%"},
    {"field": "return_1w", "label": "1주 수익률", "unit": "%"},
    {"field": "return_1m", "label": "1개월 수익률", "unit": "%"},
    {"field": "return_3m", "label": "3개월 수익률", "unit": "%"},
    {"field": "return_6m", "label": "6개월 수익률", "unit": "%"},
    {"field": "return_1y", "label": "1년 수익률", "unit": "%"},
    {"field": "trade_value", "label": "거래대금", "unit": "원"},
    {"field": "market_cap", "label": "시가총액", "unit": "통화", "sparse": True},
    {"field": "pe_ratio", "label": "PER", "unit": "배", "sparse": True},
    {"field": "pb_ratio", "label": "PBR", "unit": "배", "sparse": True},
    {"field": "roe", "label": "ROE", "unit": "%", "sparse": True},
]


class LimitError(MpError):
    status_code = 400
    code = "limit_reached"


class ScreenRequest(BaseModel):
    filters: dict[str, Any] = Field(default_factory=dict)
    limit: int = Field(default=100, ge=1, le=MAX_LIMIT)


class SaveRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: Optional[str] = Field(default=None, max_length=500)
    filters: dict[str, Any] = Field(default_factory=dict)


class SaveUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    description: Optional[str] = Field(default=None, max_length=500)
    filters: Optional[dict[str, Any]] = None


def clean_filters(filters: dict[str, Any]) -> dict[str, Any]:
    """조건 → 스크리너 파라미터. 모르는 키 · 빈 값은 버린다 (범위는 숫자만)."""
    out: dict[str, Any] = {}
    for k, v in (filters or {}).items():
        if v is None or v == "":
            continue
        if k in SCALARS:
            if k == "sort_by" and v not in SCREENER_SORTS:
                continue
            out[k] = bool(v) if k == "ascending" else str(v)
            continue
        base, _, side = k.rpartition("_")
        if base in RANGE_FIELDS and side in ("min", "max"):
            try:
                out[k] = float(v)
            except (TypeError, ValueError):
                continue
    return out


async def run(filters: dict[str, Any], limit: int, user_id: Optional[str]) -> MpResponse:
    params = {**clean_filters(filters), "limit": min(limit, MAX_LIMIT)}
    res = await get_executor().execute("db", "EquityScreener", params, user_id=user_id)
    rows = res.to_records()
    return MpResponse(results=rows, provider=PROVIDER, extra={"filters": params, "count": len(rows),
                                                              "price_date": max((str(r.get("price_date")) for r in rows if r.get("price_date")), default=None)})


def _presets(db: Session) -> list[QuantFactorCatalog]:
    return (db.query(QuantFactorCatalog).filter(QuantFactorCatalog.category == PRESET_CATEGORY, QuantFactorCatalog.use_yn == "Y")
            .order_by(QuantFactorCatalog.sort_order, QuantFactorCatalog.key).all())


def _preset_row(p: QuantFactorCatalog) -> dict[str, Any]:
    try:
        filters = json.loads(p.params or "{}")
    except ValueError:
        filters = {}
    return {"id": p.key, "name": p.name_ko or p.name, "description": p.desc, "filters": filters}


def _saved(db: Session, user_id: str, screener_id: str) -> SavedScreener:
    s = db.query(SavedScreener).filter(SavedScreener.screener_id == screener_id, SavedScreener.user_id == user_id).first()
    if s is None:
        raise NotFoundError("Screener not found")
    return s


@router.post("/screen")
async def screen(body: ScreenRequest, user: User = Depends(get_current_user)) -> MpResponse:
    return await run(body.filters, body.limit, user.user_id)


@router.get("/presets")
def presets(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> MpResponse:
    return MpResponse(results=[_preset_row(p) for p in _presets(db)], provider=PROVIDER)


@router.post("/presets/{key}/run")
async def run_preset(key: str, limit: int = Query(100, ge=1, le=MAX_LIMIT), db: Session = Depends(get_db),
                     user: User = Depends(get_current_user)) -> MpResponse:
    p = next((p for p in _presets(db) if p.key == key), None)
    if p is None:
        raise NotFoundError("Preset not found")
    return await run(_preset_row(p)["filters"], limit, user.user_id)


@router.get("/sectors")
def sectors(data: Optional[Session] = Depends(get_data_db), user: User = Depends(get_current_user)) -> MpResponse:
    if data is None:
        return MpResponse(results=[], provider=PROVIDER)
    m = MBS_IN_STBD_MST
    names = [s for (s,) in data.query(m.sector).filter(m.is_active.is_(True), m.sector.isnot(None)).distinct() if s and s.strip()]
    return MpResponse(results=sorted(names), provider=PROVIDER)


@router.get("/fields")
def fields(user: User = Depends(get_current_user)) -> MpResponse:
    return MpResponse(results=FIELDS, provider=PROVIDER, extra={"sorts": SCREENER_SORTS})


@router.get("/saved")
def list_saved(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> MpResponse:
    rows = db.query(SavedScreener).filter(SavedScreener.user_id == user.user_id).order_by(SavedScreener.created_at).all()
    return MpResponse(results=[s.to_dict() for s in rows], provider=PROVIDER)


@router.post("/save")
def save(body: SaveRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> MpResponse:
    mine = db.query(SavedScreener).filter(SavedScreener.user_id == user.user_id).all()
    if len(mine) >= MAX_SAVED:
        raise LimitError(f"조건은 {MAX_SAVED}개까지 저장할 수 있습니다")
    if any(s.name == body.name.strip() for s in mine):
        raise ConflictError("같은 이름의 조건이 있습니다")
    now = datetime.utcnow()
    s = SavedScreener(screener_id=f"scrn_{uuid.uuid4().hex[:16]}", user_id=user.user_id, name=body.name.strip(),
                      description=body.description, filters=json.dumps(clean_filters(body.filters), ensure_ascii=False),
                      is_active=True, created_at=now, updated_at=now)
    db.add(s)
    db.commit()
    return MpResponse(results=[s.to_dict()], provider=PROVIDER)


@router.put("/saved/{screener_id}")
def update_saved(screener_id: str, body: SaveUpdateRequest, db: Session = Depends(get_db),
                 user: User = Depends(get_current_user)) -> MpResponse:
    s = _saved(db, user.user_id, screener_id)
    if body.name is not None:
        if db.query(SavedScreener).filter(SavedScreener.user_id == user.user_id, SavedScreener.name == body.name.strip(),
                                          SavedScreener.screener_id != s.screener_id).first():
            raise ConflictError("같은 이름의 조건이 있습니다")
        s.name = body.name.strip()
    if body.description is not None:
        s.description = body.description
    if body.filters is not None:
        s.filters = json.dumps(clean_filters(body.filters), ensure_ascii=False)
    s.updated_at = datetime.utcnow()
    db.commit()
    return MpResponse(results=[s.to_dict()], provider=PROVIDER)


@router.post("/saved/{screener_id}/run")
async def run_saved(screener_id: str, limit: int = Query(100, ge=1, le=MAX_LIMIT), db: Session = Depends(get_db),
                    user: User = Depends(get_current_user)) -> MpResponse:
    s = _saved(db, user.user_id, screener_id)
    filters = s.to_dict()["filters"]
    s.last_run = datetime.utcnow()
    db.commit()
    return await run(filters, limit, user.user_id)


@router.delete("/saved/{screener_id}")
def delete_saved(screener_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> MpResponse:
    db.delete(_saved(db, user.user_id, screener_id))
    db.commit()
    return MpResponse(results=[], provider=PROVIDER, extra={"deleted": screener_id})
