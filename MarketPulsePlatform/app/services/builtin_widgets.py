"""기본 제공 위젯 행(user_widgets, user_id NULL) ↔ 같은 모양의 dict — 지문(spec_hash)을 낼 때 쓴다.

기본 제공 위젯의 정의는 **DB 행이 전부다** — 파일에서 읽거나 파일과 맞추지 않는다 (위젯 관리는 DB 로만).
row_to_spec(행) 은 값이 있는 칸만 담은 dict 를 돌려준다. 사용자 위젯이 기본 위젯을 고쳐 만든 것인지(origin)
원본이 바뀌었는지 볼 때 그 지문(spec_hash)을 비교한다.

    {
      "widget_id": "quant-ranking", "sort_seq": 380, "name": ..., "view_type": "table", ...,
      "size": {"w": 5, "h": 6, "min_w": 4, "min_h": 3},
      "params":  [{"param_name", "label", "param_value", "options": [{"option_value", "label", "option_params"}]}],
      "fields":  [{"field_name", "field_role", "format", "label", "width", "sub_field", "quote_field"}],
      "tabs":    [{"tab_code", "label", "filter", "empty_text", "items": [{"symbol", "name"}]}],
      "options": {"이름": "값"},
      "screens": [{"screen", "tab", "x", "y", "w", "h"}]       # screen '*' = 모든 화면의 메뉴에만
    }
"""
import hashlib
import json

from MarketPulsePlatform.app.db.orm import UserWidget

DEFAULT_GROUP = "Home"

# 위젯 칸 (파일 키 = 컬럼 이름) — 순서는 파일에 쓰는 순서
COLUMNS = (
    "name", "description", "group_name", "view_type", "use_yn", "title", "endpoint", "data_path", "source",
    "source_note", "transform", "quote_key", "refresh_sec", "live_yn", "default_symbol", "empty_text",
)
# 값이 이것이면 파일에 적지 않는다 (DB 기본값)
DEFAULTS = {"use_yn": "Y", "live_yn": "N", "group_name": DEFAULT_GROUP}
FIELD_COLUMNS = ("field_name", "field_role", "format", "label", "width", "sub_field", "quote_field")
TAB_COLUMNS = ("tab_code", "label", "filter", "empty_text")


def _compact(d: dict) -> dict:
    """None · 빈 목록 · 빈 dict 은 뺀다 — 파일에 적지 않는 값."""
    return {k: v for k, v in d.items() if v is not None and v != [] and v != {}}


def spec_hash(spec: dict) -> str:
    text = json.dumps(spec, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# ── 행 → dict ─────────────────────────────────────────────────────────────────

def row_to_spec(w: UserWidget) -> dict:
    spec = {"widget_id": w.widget_id, "sort_seq": w.sort_seq}
    for c in COLUMNS:
        v = getattr(w, c)
        if v is not None and DEFAULTS.get(c) != v:
            spec[c] = v
    spec["size"] = _compact({"w": w.size_w, "h": w.size_h, "min_w": w.min_w, "min_h": w.min_h})
    spec["params"] = [
        _compact({
            "param_name": p.param_name, "label": p.label, "param_value": p.param_value,
            "options": [
                _compact({"option_value": o.option_value, "label": o.label, "option_params": o.option_params})
                for o in p.options
            ],
        })
        for p in w.params
    ]
    spec["fields"] = [_compact({c: getattr(f, c) for c in FIELD_COLUMNS}) for f in w.fields]
    spec["tabs"] = [
        _compact({**{c: getattr(t, c) for c in TAB_COLUMNS},
                  "items": [{"symbol": i.symbol, "name": i.name} for i in t.items]})
        for t in w.tabs
    ]
    spec["options"] = {o.opt_name: o.opt_value for o in sorted(w.options, key=lambda o: o.opt_name)}
    spec["screens"] = [
        _compact({"screen": s.screen, "tab": s.tab, "x": s.pos_x, "y": s.pos_y, "w": s.pos_w, "h": s.pos_h})
        for s in sorted(w.screens, key=lambda s: s.screen)
    ]
    return _compact(spec)
