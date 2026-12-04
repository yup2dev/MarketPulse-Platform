"""조회 파라미터 · 데이터 행의 베이스 모델.

    class FredSeriesQueryParams(SeriesQueryParams):
        __alias_dict__ = {"symbol": "series_id"}                  # 표준 이름 → 데이터 소스 파라미터 이름
        __json_schema_extra__ = {"frequency": {"choices": ["d", "w", "m"]}}   # 필드별 화면 힌트

    class EcosSeriesData(EcosSeriesData):
        __alias_dict__ = {"date": "TIME", "value": "DATA_VALUE"}  # 표준 이름 → 데이터 소스 키

  - __alias_dict__ 는 두 모델 모두 '표준 이름 → 소스 이름' 방향이다.
      QueryParams  to_source_params() 가 표준 이름을 소스 이름으로 바꿔 내보낸다
      Data         검증할 때 소스 키를 표준 이름으로 받아들인다 (표준 이름으로 와도 된다)
  - __json_schema_extra__ 는 JSON 스키마의 그 필드에 합쳐진다 (choices · multiple_items_allowed …) — 화면 폼 · /docs 가 읽는다.
  - 둘 다 상속된다. 하위 클래스에 적은 것이 같은 이름을 덮어쓴다.

표준 모델(core/standard_models)은 이 둘을 바로 상속하고, provider 모델은 표준 모델을 상속한다.
그래서 provider 가 달라도 같은 표준 모델이면 화면이 받는 꼴이 같다.
"""
from typing import Any

from pydantic import BaseModel, ConfigDict, model_validator


def merged_class_dict(cls: type, name: str) -> dict[str, Any]:
    """MRO 를 따라 클래스 속성 dict 를 합친다 — 아래(하위 클래스)가 이긴다."""
    out: dict[str, Any] = {}
    for klass in reversed(cls.__mro__):
        out.update(klass.__dict__.get(name) or {})
    return out


def field_schema_extra(cls: type, field: str) -> dict[str, Any]:
    """한 필드의 화면 힌트 — __json_schema_extra__ 를 상속 순서대로 합친 것."""
    extra: dict[str, Any] = {}
    for klass in reversed(cls.__mro__):
        extra.update((klass.__dict__.get("__json_schema_extra__") or {}).get(field) or {})
    return extra


def _add_field_extras(schema: dict[str, Any], cls: type) -> None:
    """JSON 스키마의 properties 에 __json_schema_extra__ 를 합친다."""
    for name, prop in (schema.get("properties") or {}).items():
        prop.update(field_schema_extra(cls, name))


class QueryParams(BaseModel):
    """조회 파라미터 베이스 — 모르는 파라미터는 막는다 (422)."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True, json_schema_extra=_add_field_extras)

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        _check_names(cls, "__json_schema_extra__")

    @classmethod
    def __pydantic_init_subclass__(cls, **kwargs: Any) -> None:
        super().__pydantic_init_subclass__(**kwargs)
        unknown = set(cls.__dict__.get("__json_schema_extra__") or {}) - set(cls.model_fields)
        if unknown:
            raise TypeError(f"{cls.__name__}.__json_schema_extra__: 없는 필드 {sorted(unknown)}")
        unknown = set(cls.__dict__.get("__alias_dict__") or {}) - set(cls.model_fields)
        if unknown:
            raise TypeError(f"{cls.__name__}.__alias_dict__: 없는 필드 {sorted(unknown)}")

    def to_source_params(self) -> dict[str, Any]:
        """None 을 뺀 값을 데이터 소스 이름으로 — 보낼 값이라 JSON 꼴로 (날짜 → 'YYYY-MM-DD')."""
        aliases = merged_class_dict(type(self), "__alias_dict__")
        return {aliases.get(k, k): v for k, v in self.model_dump(mode="json", exclude_none=True).items()}


class Data(BaseModel):
    """데이터 행 베이스 — 선언하지 않은 칸도 버리지 않는다 (extra="allow")."""

    model_config = ConfigDict(extra="allow", populate_by_name=True, json_schema_extra=_add_field_extras)

    @model_validator(mode="before")
    @classmethod
    def _rename_source_keys(cls, values: Any) -> Any:
        aliases = merged_class_dict(cls, "__alias_dict__")
        if not isinstance(values, dict) or not aliases:
            return values
        to_field = {source: field for field, source in aliases.items()}
        return {to_field.get(k, k): v for k, v in values.items()}


def _check_names(cls: type, name: str) -> None:
    value = cls.__dict__.get(name)
    if value is not None and not isinstance(value, dict):
        raise TypeError(f"{cls.__name__}.{name} 는 dict 여야 합니다")
