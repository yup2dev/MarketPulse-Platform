"""위젯 설정 — 사용자 정의 위젯(API → 매핑 → 위젯 → 화면 등록)과 위젯 목록 관리.

테이블 구성은 models/orm/user.py 의 주석 참고. 이 모듈은
  - 코드값 · 화면 변수 — 공통 코드 표(common_codes)에서 읽어 선택지를 내고 같은 값으로 검증한다
  - 위젯 종류 목록(widget_types) — 관리자가 고치는 목록
  - 사용자 정의 위젯의 검증·CRUD (자식 행은 저장할 때 통째로 바꾼다)
  - 기본 제공 위젯의 사용자별 설정(사용 여부·내놓을 화면)
  - 기본 제공 위젯의 정의(user_id NULL 인 행) — **DB 행 그대로** 화면이 그릴 모양으로 돌려준다
    (파일과 맞추지 않는다 — 위젯 관리는 DB 로만)
을 맡는다.
"""
import logging
import re
import threading
import uuid
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qsl

from sqlalchemy.orm import Session

from MarketPulsePlatform.app.db.orm import (
    CommonCode, UserScreenGroup, UserWidget, UserWidgetField, UserWidgetOption, UserWidgetOrigin, UserWidgetParam,
    UserWidgetParamOption, UserWidgetPref, UserWidgetPrefScreen, UserWidgetScreen, UserWidgetTab,
    UserWidgetTabItem, WidgetType,
)
from MarketPulsePlatform.app.services import builtin_widgets, widget_sources

log = logging.getLogger(__name__)

# ── 코드값 — 공통 코드 표(common_codes) ───────────────────────────────────────
# { 코드그룹: [{ value, name, (kind) }] }. 프론트는 이 목록으로 select 를 그리고, 서버는 같은 목록으로 저장 값을 검증한다.
# 위젯 종류(VIEW_TYPE)는 widget_types 표, 화면 변수는 SCREEN_VAR 그룹 (bind_type=VAR 가 가리킬 수 있는 이름 —
# symbol · period 처럼 화면이 값을 채운다). CREDENTIAL_FIELD 는 provider 키 칸 이름이라 위젯 선택지에 넣지 않는다.
VARIABLE_GROUP = "SCREEN_VAR"
NOT_WIDGET_CODES = {VARIABLE_GROUP, "CREDENTIAL_FIELD"}


def load_codes(db: Session) -> Dict[str, List[Dict[str, Any]]]:
    """켜진 공통 코드 — 그룹마다 sort_seq 순. attr 는 kind 로 낸다 (RENDERER: table · chart · kv)."""
    out: Dict[str, List[Dict[str, Any]]] = {}
    rows = (db.query(CommonCode).filter(CommonCode.use_yn == "Y")
            .order_by(CommonCode.code_group, CommonCode.sort_seq, CommonCode.code))
    for r in rows:
        item: Dict[str, Any] = {"value": r.code, "name": r.name}
        if r.attr:
            item["kind"] = r.attr
        out.setdefault(r.code_group, []).append(item)
    return out


def _valid(db: Session, group: str) -> set:
    return {c["value"] for c in load_codes(db).get(group, [])}


def renderer_kinds(db: Session) -> Dict[str, str]:
    """그리는 방식 → 매핑 꼴 (table · chart · kv)."""
    return {c["value"]: c.get("kind", "table") for c in load_codes(db).get("RENDERER", [])}


ALL_SCREENS = "*"

_CODE_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{0,29}$")
_WIDGET_TYPE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_\-]{0,99}$")


class UserWidgetError(ValueError):
    """정의가 잘못됨 — 라우트가 400 으로 돌려준다."""


class WidgetTypeInUse(UserWidgetError):
    """쓰는 위젯이 있어 지울 수 없음 — 라우트가 409 로 돌려준다."""


# ── 위젯 종류 목록 (widget_types) ─────────────────────────────────────────────

class WidgetTypeService:
    """③단계 '보여 줄 위젯' 의 목록. 읽기는 모든 사용자, 쓰기는 관리자(routes/admin.py)."""

    @staticmethod
    def list(db: Session) -> List[WidgetType]:
        return db.query(WidgetType).order_by(WidgetType.sort_seq.asc(), WidgetType.type_code.asc()).all()

    @staticmethod
    def to_code(t: WidgetType, kinds: Dict[str, str]) -> dict:
        return {
            "value": t.type_code,
            "name": t.name,
            "renderer": t.renderer,
            "kind": kinds.get(t.renderer, "table"),
            "use_yn": t.use_yn,
            "sort_seq": t.sort_seq,
        }

    @staticmethod
    def create(db: Session, data: dict) -> WidgetType:
        code = (data.get("type_code") or "").strip()
        if not _CODE_RE.match(code):
            raise UserWidgetError("코드는 영문자로 시작하는 영문·숫자·_·- 30자 이내여야 합니다")
        existing = {t.type_code: t for t in WidgetTypeService.list(db)}
        if code in existing:
            raise UserWidgetError(f"위젯 종류 '{code}' 은(는) 이미 있습니다")
        if data.get("renderer") not in _valid(db, "RENDERER"):
            raise UserWidgetError(f"'{data.get('renderer')}' 은(는) RENDERER 코드가 아닙니다")
        name = (data.get("name") or "").strip()
        if not name:
            raise UserWidgetError("이름이 비어 있습니다")
        t = WidgetType(
            type_code=code, name=name, renderer=data["renderer"],
            use_yn="N" if data.get("use_yn") == "N" else "Y",
            sort_seq=int(data["sort_seq"]) if data.get("sort_seq") is not None
            else max((x.sort_seq for x in existing.values()), default=0) + 10,
        )
        db.add(t)
        db.commit()
        db.refresh(t)
        return t

    @staticmethod
    def update(db: Session, code: str, data: dict) -> Optional[WidgetType]:
        t = db.query(WidgetType).filter(WidgetType.type_code == code).first()
        if not t:
            return None
        if data.get("name") is not None:
            name = data["name"].strip()
            if not name:
                raise UserWidgetError("이름이 비어 있습니다")
            t.name = name
        if data.get("renderer") is not None:
            if data["renderer"] not in _valid(db, "RENDERER"):
                raise UserWidgetError(f"'{data['renderer']}' 은(는) RENDERER 코드가 아닙니다")
            t.renderer = data["renderer"]
        if data.get("use_yn") in ("Y", "N"):
            t.use_yn = data["use_yn"]
        if data.get("sort_seq") is not None:
            t.sort_seq = int(data["sort_seq"])
        db.commit()
        db.refresh(t)
        return t

    @staticmethod
    def delete(db: Session, code: str) -> bool:
        t = db.query(WidgetType).filter(WidgetType.type_code == code).first()
        if not t:
            return False
        used = db.query(UserWidget).filter(UserWidget.view_type == code).count()
        if used:
            # 지우면 그 위젯들이 그려지지 않는다. 숨기려면 use_yn=N 으로.
            raise WidgetTypeInUse(f"이 종류를 쓰는 위젯이 {used}개 있어 지울 수 없습니다 (사용 안 함으로 바꾸세요)")
        db.delete(t)
        db.commit()
        return True


def get_codes(db: Session) -> dict:
    """설정 화면이 쓰는 모든 선택지 — 고정 코드 + 위젯 종류(DB) + 화면 변수."""
    loaded = load_codes(db)
    codes = {g: c for g, c in loaded.items() if g not in NOT_WIDGET_CODES}
    kinds = {c["value"]: c.get("kind", "table") for c in loaded.get("RENDERER", [])}
    codes["VIEW_TYPE"] = [WidgetTypeService.to_code(t, kinds) for t in WidgetTypeService.list(db)]
    variables = [{"name": c["value"], "label": c["name"]} for c in loaded.get(VARIABLE_GROUP, [])]
    return {"codes": codes, "variables": variables}


def serialize(db: Session, widgets: List[UserWidget]) -> List[dict]:
    """정의 + 그리는 방식(renderer) + 원본 상태. 종류가 지워졌으면 표로 그린다."""
    renderer = {t.type_code: t.renderer for t in WidgetTypeService.list(db)}
    origins = _origin_states(db, widgets)
    return [
        {**w.to_dict(), "renderer": renderer.get(w.view_type, "table"), "origin": origins.get(w.widget_id)}
        for w in widgets
    ]


def _origin_hash(w: UserWidget) -> str:
    return builtin_widgets.spec_hash(builtin_widgets.row_to_spec(w))


def _origin_states(db: Session, widgets: List[UserWidget]) -> Dict[str, dict]:
    """복사해 만든 위젯의 원본 상태 — updated: 복사한 뒤 원본이 바뀜 · missing: 원본이 지워짐.
    알리기만 한다. 사용자 위젯은 원본을 따라 바뀌지 않는다."""
    links = {w.widget_id: w.origin for w in widgets if w.origin is not None}
    if not links:
        return {}
    ids = {o.origin_widget_id for o in links.values()}
    current = {o.widget_id: _origin_hash(o) for o in db.query(UserWidget).filter(UserWidget.widget_id.in_(ids))}
    return {
        wid: {
            "widget_id": o.origin_widget_id,
            "missing": o.origin_widget_id not in current,
            "updated": o.origin_widget_id in current and current[o.origin_widget_id] != o.origin_hash,
        }
        for wid, o in links.items()
    }


def _origin_link(db: Session, user_id: str, origin_id: Optional[str]) -> Optional[UserWidgetOrigin]:
    """복사할 원본 — 기본 제공 위젯이거나 내 위젯이어야 한다. 지금 지문을 함께 적는다."""
    if not origin_id:
        return None
    origin = db.get(UserWidget, origin_id)
    if origin is None or origin.user_id not in (None, user_id):
        raise UserWidgetError(f"원본 위젯 '{origin_id}' 을(를) 찾을 수 없습니다")
    return UserWidgetOrigin(origin_widget_id=origin_id, origin_hash=_origin_hash(origin))


# ── 사용자 정의 위젯 ──────────────────────────────────────────────────────────

def _api_exists(provider: str, model: str) -> bool:
    from MarketPulsePlatform.app.deps import get_registry

    return any(p.name == provider and model in p.fetcher_dict for p in get_registry().providers())


def _check(codes: Dict[str, set], group: str, value: str, what: str) -> None:
    if value not in codes.get(group, set()):
        raise UserWidgetError(f"{what}: '{value}' 은(는) {group} 코드가 아닙니다")


def _validate(db: Session, provider: str, model: str, view_type: str,
              params: List[dict], fields: List[dict]) -> None:
    if not _api_exists(provider, model):
        raise UserWidgetError(f"API '{provider}/{model}' 을(를) 찾을 수 없습니다")
    types = {t.type_code: t for t in WidgetTypeService.list(db)}
    loaded = load_codes(db)
    codes = {g: {c["value"] for c in items} for g, items in loaded.items()}
    kinds = {c["value"]: c.get("kind", "table") for c in loaded.get("RENDERER", [])}
    if view_type not in types:
        raise UserWidgetError(f"view_type: '{view_type}' 은(는) VIEW_TYPE(위젯 종류)에 없습니다")

    seen = set()
    for p in params:
        name = (p.get("param_name") or "").strip()
        if not name:
            raise UserWidgetError("파라미터 이름이 비어 있습니다")
        if name in seen:
            raise UserWidgetError(f"파라미터 '{name}' 이(가) 두 번 들어 있습니다")
        seen.add(name)
        _check(codes, "BIND_TYPE", p.get("bind_type", ""), f"파라미터 '{name}'")
        if p["bind_type"] == "VAR" and p.get("var_name") not in codes.get(VARIABLE_GROUP, set()):
            raise UserWidgetError(f"파라미터 '{name}': 화면 변수 '{p.get('var_name')}' 은(는) 없습니다")
        if p["bind_type"] == "FIXED" and p.get("param_value") in (None, ""):
            raise UserWidgetError(f"파라미터 '{name}': 고정값이 비어 있습니다")

    seen = set()
    for f in fields:
        name = (f.get("field_name") or "").strip()
        if not name:
            raise UserWidgetError("필드 이름이 비어 있습니다")
        if name in seen:
            raise UserWidgetError(f"필드 '{name}' 이(가) 두 번 들어 있습니다")
        seen.add(name)
        _check(codes, "FIELD_ROLE", f.get("field_role", "COLUMN"), f"필드 '{name}'")
        _check(codes, "FIELD_FORMAT", f.get("format", "auto"), f"필드 '{name}'")

    if kinds.get(types[view_type].renderer) == "chart" and fields:
        roles = [f.get("field_role", "COLUMN") for f in fields]
        if roles.count("X") > 1:
            raise UserWidgetError("차트 가로축(X)은 하나만 고를 수 있습니다")
        # X·Y 를 둘 다 비우면 자동 감지에 맡긴다. 한쪽만 고른 건 실수다.
        if ("X" in roles) != ("Y" in roles):
            raise UserWidgetError("차트는 가로축(X)과 값(Y)을 함께 골라야 합니다")


def _clean_screens(screens: List[str]) -> List[str]:
    uniq = sorted({s.strip() for s in screens if s and s.strip()})
    # '*' 가 있으면 나머지는 뜻이 없다
    return [ALL_SCREENS] if ALL_SCREENS in uniq else uniq


def _set_children(w: UserWidget, params: Optional[List[dict]],
                  fields: Optional[List[dict]], screens: Optional[List[str]]) -> None:
    """자식 행을 통째로 바꾼다 (None 이면 그대로 둔다). 순서 = 받은 순서."""
    if params is not None:
        w.params = [
            UserWidgetParam(
                param_seq=i,
                param_name=p["param_name"].strip(),
                bind_type=p["bind_type"],
                param_value=None if p.get("param_value") is None else str(p["param_value"]),
                var_name=p.get("var_name") if p["bind_type"] == "VAR" else None,
            )
            for i, p in enumerate(params)
        ]
    if fields is not None:
        w.fields = [
            UserWidgetField(
                field_seq=i,
                field_name=f["field_name"].strip(),
                field_role=f.get("field_role", "COLUMN"),
                label=(f.get("label") or "").strip() or None,
                format=f.get("format", "auto"),
            )
            for i, f in enumerate(fields)
        ]
    if screens is not None:
        w.screens = [UserWidgetScreen(screen=s) for s in _clean_screens(screens)]


class UserWidgetService:

    @staticmethod
    def list(db: Session, user_id: str, screen: Optional[str] = None) -> List[UserWidget]:
        """내 위젯. screen 을 주면 그 화면에 내놓은(use_yn=Y) 것만."""
        rows = (
            db.query(UserWidget)
            .filter(UserWidget.user_id == user_id)
            .order_by(UserWidget.sort_seq.asc(), UserWidget.created_at.asc())
            .all()
        )
        if screen is None:
            return rows
        return [
            w for w in rows
            if w.use_yn == "Y" and any(s.screen in (screen, ALL_SCREENS) for s in w.screens)
        ]

    @staticmethod
    def get(db: Session, user_id: str, widget_id: str) -> Optional[UserWidget]:
        return (
            db.query(UserWidget)
            .filter(UserWidget.widget_id == widget_id, UserWidget.user_id == user_id)
            .first()
        )

    @staticmethod
    def create(db: Session, user_id: str, data: dict) -> UserWidget:
        params = data.get("params") or []
        fields = data.get("fields") or []
        _validate(db, data["provider"], data["model"], data.get("view_type", "table"), params, fields)

        w = UserWidget(
            widget_id=f"uw_{uuid.uuid4().hex[:12]}",
            user_id=user_id,
            name=data["name"].strip(),
            description=(data.get("description") or "").strip() or None,
            group_name=(data.get("group_name") or "").strip() or None,
            provider=data["provider"],
            model=data["model"],
            view_type=data.get("view_type", "table"),
            use_yn="N" if data.get("use_yn") == "N" else "Y",
            sort_seq=int(data.get("sort_seq") or 0),
        )
        _set_children(w, params, fields, data.get("screens") or [ALL_SCREENS])
        # 고쳐 저장한 기본 위젯이면 원본을 적어 둔다 — 행은 통째로 새로 만든다 (원본을 따라가지 않는다)
        w.origin = _origin_link(db, user_id, data.get("origin_widget_id"))
        db.add(w)
        db.commit()
        db.refresh(w)
        widget_sources.invalidate(user_id)             # 데이터 API 허용 집합이 바뀐다
        return w

    @staticmethod
    def update(db: Session, user_id: str, widget_id: str, data: dict) -> Optional[UserWidget]:
        """부분 수정 — 안 보낸 항목은 그대로 둔다 (use_yn 만 바꾸는 토글도 이걸 쓴다)."""
        w = UserWidgetService.get(db, user_id, widget_id)
        if not w:
            return None

        provider = data.get("provider", w.provider)
        model = data.get("model", w.model)
        view_type = data.get("view_type", w.view_type)
        params = data.get("params")
        fields = data.get("fields")
        _validate(
            db, provider, model, view_type,
            params if params is not None else [p.to_dict() for p in w.params],
            fields if fields is not None else [f.to_dict() for f in w.fields],
        )

        w.provider, w.model, w.view_type = provider, model, view_type
        if "name" in data and data["name"]:
            w.name = data["name"].strip()
        if "description" in data:
            w.description = (data["description"] or "").strip() or None
        if "group_name" in data:
            w.group_name = (data["group_name"] or "").strip() or None
        if data.get("use_yn") in ("Y", "N"):
            w.use_yn = data["use_yn"]
        if data.get("sort_seq") is not None:
            w.sort_seq = int(data["sort_seq"])

        # 복합 PK(widget_id, seq)라 같은 키로 새 행을 넣기 전에 옛 행을 먼저 지운다
        if params is not None:
            w.params = []
        if fields is not None:
            w.fields = []
        if data.get("screens") is not None:
            w.screens = []
        db.flush()
        _set_children(w, params, fields, data.get("screens"))

        db.commit()
        db.refresh(w)
        widget_sources.invalidate(user_id)
        return w

    @staticmethod
    def delete(db: Session, user_id: str, widget_id: str) -> bool:
        w = UserWidgetService.get(db, user_id, widget_id)
        if not w:
            return False
        db.delete(w)
        db.commit()
        widget_sources.invalidate(user_id)
        return True


# ── 기본 제공 위젯의 사용자별 설정 ────────────────────────────────────────────

class WidgetPrefService:
    """코드에 정의된 위젯(프론트 레지스트리)을 사용자가 켜고 끄고, 내놓을 화면을 고른다.

    기본값(사용함 + 코드의 기본 배치)과 같은 위젯은 행을 두지 않는다 — 목록에 없는 위젯은 기본값이다.
    위젯 정의는 프론트에 있어 서버는 id 가 실제로 있는지 모른다. 형식만 확인한다.
    """

    @staticmethod
    def list(db: Session, user_id: str) -> List[dict]:
        screens: Dict[str, List[str]] = {}
        for s in db.query(UserWidgetPrefScreen).filter(UserWidgetPrefScreen.user_id == user_id):
            screens.setdefault(s.widget_type, []).append(s.screen)
        use = {p.widget_type: p.use_yn
               for p in db.query(UserWidgetPref).filter(UserWidgetPref.user_id == user_id)}
        return [
            {"widget_type": t, "use_yn": use.get(t, "Y"), "screens": sorted(screens.get(t, []))}
            for t in sorted(set(use) | set(screens))
        ]

    @staticmethod
    def set(db: Session, user_id: str, widget_type: str,
            use_yn: Optional[str] = None, screens: Optional[List[str]] = None) -> dict:
        if not _WIDGET_TYPE_RE.match(widget_type or ""):
            raise UserWidgetError(f"위젯 id '{widget_type}' 형식이 잘못됐습니다")
        if use_yn is not None and use_yn not in ("Y", "N"):
            raise UserWidgetError("use_yn 은 Y 또는 N 입니다")

        if use_yn is not None:
            pref = (
                db.query(UserWidgetPref)
                .filter(UserWidgetPref.user_id == user_id, UserWidgetPref.widget_type == widget_type)
                .first()
            )
            if use_yn == "Y":
                if pref:
                    db.delete(pref)      # 기본값으로 돌아가면 행을 지운다
            elif pref:
                pref.use_yn = "N"
            else:
                db.add(UserWidgetPref(user_id=user_id, widget_type=widget_type, use_yn="N"))

        if screens is not None:
            db.query(UserWidgetPrefScreen).filter(
                UserWidgetPrefScreen.user_id == user_id,
                UserWidgetPrefScreen.widget_type == widget_type,
            ).delete()
            # '*'(모든 화면) = 화면을 제한하지 않음 = 행 없음
            for s in _clean_screens(screens):
                if s != ALL_SCREENS:
                    db.add(UserWidgetPrefScreen(user_id=user_id, widget_type=widget_type, screen=s))

        db.commit()
        current = next((p for p in WidgetPrefService.list(db, user_id) if p["widget_type"] == widget_type), None)
        return current or {"widget_type": widget_type, "use_yn": "Y", "screens": []}


# ── 기본 제공 위젯의 정의 (user_id NULL) ─────────────────────────────────────
# 정의는 DB 행이 전부다. 고치려면 행을 고친다 (관리자 화면 · DB 에 직접 적재) — 파일에서 넣거나 맞추지 않는다.

def _builtin_dict(w: UserWidget) -> dict:
    """화면(프론트 widget/registry/builtinWidgets.js)이 받는 모양."""
    return {
        "widget_id": w.widget_id,
        "name": w.name,
        "description": w.description,
        "group_name": w.group_name,
        "title": w.title,
        "view_type": w.view_type,
        "endpoint": w.endpoint,
        "data_path": w.data_path,
        "source": [s.strip() for s in (w.source or "").split(",") if s.strip()],
        "source_note": w.source_note,
        "transform": w.transform,
        "quote_key": w.quote_key,
        "refresh_sec": w.refresh_sec,
        "live_yn": w.live_yn,
        "default_symbol": w.default_symbol,
        "empty_text": w.empty_text,
        "sort_seq": w.sort_seq,
        "size": {"w": w.size_w, "h": w.size_h, "minW": w.min_w, "minH": w.min_h},
        "params": [
            {
                "param_name": p.param_name,
                "label": p.label,
                "param_value": p.param_value,
                "options": [
                    {"value": o.option_value, "label": o.label,
                     "params": dict(parse_qsl(o.option_params or "", keep_blank_values=True))}
                    for o in p.options
                ],
            }
            for p in w.params
        ],
        "fields": [
            {"field_name": f.field_name, "field_role": f.field_role, "label": f.label, "format": f.format,
             "width": f.width, "sub_field": f.sub_field, "quote_field": f.quote_field}
            for f in w.fields
        ],
        "tabs": [
            {"tab_code": t.tab_code, "label": t.label, "filter": t.filter, "empty_text": t.empty_text,
             "items": [{"symbol": i.symbol, "name": i.name} for i in t.items]}
            for t in w.tabs
        ],
        "options": {o.opt_name: o.opt_value for o in w.options},
        "screens": sorted(
            ({"screen": s.screen, "tab": s.tab, "x": s.pos_x, "y": s.pos_y, "w": s.pos_w, "h": s.pos_h}
             for s in w.screens),
            key=lambda s: s["screen"],
        ),
        "updated_at": w.updated_at.isoformat() if w.updated_at else None,
    }


class BuiltinWidgetService:
    """기본 제공 위젯 — 모든 사용자가 같이 보는 정의. 행은 user_widgets 계열 테이블에 있다."""

    @staticmethod
    def _rows(db: Session) -> List[UserWidget]:
        return (
            db.query(UserWidget)
            .filter(UserWidget.user_id.is_(None))
            .order_by(UserWidget.sort_seq.asc(), UserWidget.widget_id.asc())
            .all()
        )

    @staticmethod
    def list(db: Session) -> List[dict]:
        """사용 중(use_yn=Y)인 기본 제공 위젯 — DB 행 그대로. 빼려면 행의 use_yn 을 N 으로."""
        rows = BuiltinWidgetService._rows(db)
        return [_builtin_dict(w) for w in rows if w.use_yn == "Y"]

    @staticmethod
    def set_layout(db: Session, screen: str, tab: str, items: List[dict]) -> dict:
        """화면 · 탭의 기본 배치를 통째로 바꾼다 (관리자) — 대시보드 밖 화면은 모두 이 배치로 고정돼 보인다.

        items = [{widget_id, x, y, w, h}] — 기본 제공 위젯만. 같은 화면의 다른 탭에 있던 위젯은 이 탭으로 옮겨 오고,
        이 탭에 있었는데 빠진 위젯은 자리만 지운다 (화면 등록 행은 남겨 위젯 메뉴에는 계속 나온다).
        """
        if not screen or screen == ALL_SCREENS:
            raise UserWidgetError("screen is required")
        known = {w.widget_id for w in BuiltinWidgetService._rows(db)}
        picked: Dict[str, dict] = {}
        for it in items:
            wid = it.get("widget_id")
            if wid not in known:
                raise UserWidgetError(f"not a builtin widget: {wid}")
            picked.setdefault(wid, it)          # 한 화면에 같은 위젯은 한 자리
        rows = {r.widget_id: r for r in db.query(UserWidgetScreen).filter(UserWidgetScreen.screen == screen)}
        for r in rows.values():
            if r.tab == tab and r.widget_id not in picked:
                r.tab = r.pos_x = r.pos_y = r.pos_w = r.pos_h = None
        for wid, it in picked.items():
            r = rows.get(wid) or UserWidgetScreen(widget_id=wid, screen=screen)
            r.tab, r.pos_x, r.pos_y, r.pos_w, r.pos_h = tab, int(it["x"]), int(it["y"]), int(it["w"]), int(it["h"])
            db.add(r)
        db.commit()
        return {"screen": screen, "tab": tab, "widgets": len(picked)}


# ── 화면 단위 파라미터 그룹 ─────────────────────────────────

class ScreenGroupService:

    @staticmethod
    def list(db: Session) -> List[dict]:
        """모든 화면의 파라미터 그룹 행 (DB 그대로) — 프론트가 화면 · 탭 · 위젯으로 골라 쓴다 (몇십 행이라 한 번에)."""
        rows = (db.query(UserScreenGroup)
                .order_by(UserScreenGroup.screen, UserScreenGroup.tab, UserScreenGroup.group_code,
                          UserScreenGroup.widget_id).all())
        return [
            {"screen": g.screen, "tab": g.tab or "", "group_code": g.group_code, "widget_id": g.widget_id,
             "param_name": g.param_name, "is_source": g.source_yn == "Y", "is_required": g.required_yn != "N"}
            for g in rows
        ]
