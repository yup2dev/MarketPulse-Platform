"""ProcessData — 가공용 Data. provider 가 받아 온 표준 모델 행에서 칸마다 함수로 값을 만든다.

    def change(row, prev):                                   # 가공 함수 — 순수 함수
        return row.close - prev.close if prev and row.close is not None and prev.close else None

    class PricePerformanceData(ProcessData):
        \"\"\"종목 성과\"\"\"

        __source__ = EquityHistoricalData                        # 무엇을 가공하나 — 표준 모델의 Data
        __calc_dict__ = {"change": change}                   # 칸 = 함수

        date: date                                           # __calc_dict__ 에 없으면 원본의 같은 이름 칸 그대로
        close: Optional[float] = None
        change: Optional[float] = None

간단한 가공(꺼내기 · 합치기 · 정렬 · 그 소스만의 계산)은 fetcher 의 extract 에서 한다.
ProcessData 는 로직을 태우는 가공 — 여러 provider 에 같이 쓰는 파생 값 · 업무 규칙 · 서버에만 둘 계산.

규칙
  - 행 하나 → 행 하나 (1:1). 순서는 원본 그대로.
  - 원본은 __source__ 를 주는 provider 아무거나 — 경로의 provider 선택지가 된다. target(local · db)과 무관하게 가공은 서버에서.
  - 칸 값
      __calc_dict__ 에 있는 칸   함수가 만든다
      없는 칸                    원본 행의 같은 이름 칸 (원본 표준 모델에 없는 이름이면 클래스 정의 때 오류)
  - 함수는 인자 이름으로 필요한 것을 받는다 (아무거나 · 몇 개든):
      row    지금 행 (원본 Data)        prev   직전 행 (첫 행이면 None)        first  첫 행
      rows   원본 행 전부 (list)        i      지금 행 번호 (0부터)             query  조회 파라미터 (QueryParams)
"""
import inspect
from typing import Any, Callable, ClassVar, Optional

from MarketPulsePlatform.core.abstract.models import Data, QueryParams

#: 가공 함수가 받을 수 있는 인자 이름
CALC_ARGS = frozenset({"row", "prev", "first", "rows", "i", "query"})


class ProcessData(Data):
    """가공용 Data 베이스."""

    #: 가공할 표준 모델의 Data 클래스
    __source__: ClassVar[Optional[type[Data]]] = None
    #: 칸 이름 → 가공 함수
    __calc_dict__: ClassVar[dict[str, Callable[..., Any]]] = {}
    #: 칸 이름 → 함수가 받을 인자 이름 (클래스 정의 때 채운다)
    _calc_args: ClassVar[dict[str, tuple[str, ...]]] = {}

    @classmethod
    def __pydantic_init_subclass__(cls, **kwargs: Any) -> None:
        super().__pydantic_init_subclass__(**kwargs)
        source = cls.__source__
        if source is None:
            return   # 중간 베이스
        if not (isinstance(source, type) and issubclass(source, Data)):
            raise TypeError(f"{cls.__name__}.__source__ 는 Data 클래스여야 합니다 ({source!r})")
        calcs = cls.__calc_dict__ or {}
        unknown = set(calcs) - set(cls.model_fields)
        if unknown:
            raise TypeError(f"{cls.__name__}.__calc_dict__: 없는 칸 {sorted(unknown)}")
        missing = [n for n in cls.model_fields if n not in calcs and n not in source.model_fields]
        if missing:
            raise TypeError(f"{cls.__name__}: {missing} 는 {source.__name__} 에 없는 칸입니다 — __calc_dict__ 에 함수를 적으세요")
        args: dict[str, tuple[str, ...]] = {}
        for name, fn in calcs.items():
            params = tuple(inspect.signature(fn).parameters)
            bad = set(params) - CALC_ARGS
            if bad:
                raise TypeError(f"{cls.__name__}.{name} 함수 {fn.__name__}: 모르는 인자 {sorted(bad)} (가능: {sorted(CALC_ARGS)})")
            args[name] = params
        cls._calc_args = args

    @classmethod
    def apply(cls, rows: list[Any], query: Optional[QueryParams] = None) -> list["ProcessData"]:
        """원본 행들 → 가공 행들 (1:1)."""
        calcs = cls.__calc_dict__ or {}
        first = rows[0] if rows else None
        out = []
        for i, row in enumerate(rows):
            given = {"row": row, "prev": rows[i - 1] if i else None, "first": first, "rows": rows, "i": i, "query": query}
            values = {
                name: calcs[name](**{a: given[a] for a in cls._calc_args[name]}) if name in calcs else _value(row, name)
                for name in cls.model_fields
            }
            out.append(cls.model_validate(values))
        return out


def _value(row: Any, name: str) -> Any:
    return row.get(name) if isinstance(row, dict) else getattr(row, name, None)
