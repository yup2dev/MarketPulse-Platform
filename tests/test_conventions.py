"""TET 관례 — fetcher 는 세 단계를 직접 쓰고, 모델은 __alias_dict__ · __json_schema_extra__ 로 소스 · 화면에 잇는다."""
import ast
import inspect
from pathlib import Path

import pytest
from pydantic import Field

from MarketPulsePlatform.core import Data, QueryParams, Registry

STEPS_EXTRACT = ("extract_data", "aextract_data")


def all_fetchers():
    reg = Registry.from_package()
    return [(f"{p}.{m}", f) for p, m, f in reg.models()]


@pytest.mark.parametrize("name,fetcher", all_fetchers())
def test_fetcher_writes_tet_steps_itself(name, fetcher):
    """세 단계를 자기 클래스에 staticmethod 로 — 베이스 기본값에 기대지 않는다 (한 파일에서 흐름이 보이게)."""
    own = fetcher.__dict__
    missing = [s for s in ("transform_query", "transform_data") if s not in own]
    if not any(s in own for s in STEPS_EXTRACT):
        missing.append("extract_data | aextract_data")
    assert not missing, f"{name}: {missing}"
    for step in ("transform_query", "transform_data", *STEPS_EXTRACT):
        if step in own:
            assert isinstance(own[step], staticmethod), f"{name}.{step} 는 @staticmethod"
    assert not {"compute", "acompute"} & set(own), f"{name}: compute 단계는 쓰지 않는다 — 가공은 extract 에서"


@pytest.mark.parametrize("name,fetcher", all_fetchers())
def test_transform_data_only_validates(name, fetcher):
    """transform_data 는 한 줄 — return [<Data>.model_validate(d) for d in data] (metadata 가 있으면 MetaResult 로 감싼 같은 꼴)."""
    src = inspect.getsource(fetcher.__dict__["transform_data"].__func__)
    body = [l.strip() for l in src.splitlines()[1:] if l.strip() and not l.strip().startswith(("def ", '"""', "#", "@"))]
    row = fetcher.row_type().__name__
    plain = f"return [{row}.model_validate(d) for d in data]"
    meta = f'return MetaResult(result=[{row}.model_validate(d) for d in data["rows"]], metadata=data["metadata"])'
    assert body in ([plain], [meta]), f"{name}: {body}"


@pytest.mark.parametrize("name,fetcher", all_fetchers())
def test_fetcher_has_docstring(name, fetcher):
    assert inspect.getdoc(fetcher), name


# ── provider 폴더 꼴 (ECOS 가 기준 — .claude/skills/mp-provider) ─────────
MODELS_DIR = Path(__file__).resolve().parents[1] / "MarketPulsePlatform" / "providers" / "models"


def provider_dirs():
    return sorted(d for d in MODELS_DIR.iterdir() if d.is_dir() and (d / "__init__.py").exists())


@pytest.mark.parametrize("pdir", provider_dirs(), ids=lambda d: d.name)
def test_provider_layout_like_ecos(pdir):
    """폴더 바로 아래 = __init__.py(등록) + 모델 파일(클래스만). 함수는 전부 utils/helpers.py 에."""
    assert (pdir / "utils" / "__init__.py").is_file() and (pdir / "utils" / "helpers.py").is_file(), f"{pdir.name}: utils/helpers.py 가 없다"
    for f in sorted(pdir.glob("*.py")):
        tree = ast.parse(f.read_text(encoding="utf-8"))
        defs = [n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
        assert not defs, f"{pdir.name}/{f.name}: 모듈 함수 {defs} → utils/helpers.py 로"
        if f.name != "__init__.py":
            fetchers = [n.name for n in tree.body if isinstance(n, ast.ClassDef) and n.name.endswith("Fetcher")]
            assert fetchers, f"{pdir.name}/{f.name}: Fetcher 가 없는 모듈 — 도우미 · 스키마는 utils/ 로"


# ── 모델 ───────────────────────────────────────────────
class BaseQ(QueryParams):
    __alias_dict__ = {"symbol": "series_id"}
    __json_schema_extra__ = {"period": {"choices": ["annual", "quarter"]}}

    symbol: str
    period: str = "annual"


class ChildQ(BaseQ):
    __alias_dict__ = {"period": "freq"}
    __json_schema_extra__ = {"symbol": {"multiple_items_allowed": True}}


class Row(Data):
    __alias_dict__ = {"date": "TIME", "value": "DATA_VALUE"}

    date: str
    value: float = Field(default=0)


def test_query_alias_dict_is_standard_to_source_and_inherited():
    assert ChildQ(symbol="X", period="quarter").to_source_params() == {"series_id": "X", "freq": "quarter"}


def test_json_schema_extra_is_merged_and_inherited():
    props = ChildQ.model_json_schema()["properties"]
    assert props["period"]["choices"] == ["annual", "quarter"]
    assert props["symbol"]["multiple_items_allowed"] is True
    assert "multiple_items_allowed" not in BaseQ.model_json_schema()["properties"]["symbol"]   # 부모는 그대로


def test_data_alias_dict_accepts_source_or_standard_keys():
    assert Row.model_validate({"TIME": "2024", "DATA_VALUE": 1.5, "EXTRA": 1}).model_dump() == {"date": "2024", "value": 1.5, "EXTRA": 1}
    assert Row.model_validate({"date": "2024"}).value == 0


def test_unknown_names_fail_at_class_definition():
    with pytest.raises(TypeError, match="__json_schema_extra__"):
        class BadExtra(QueryParams):  # noqa: F841
            __json_schema_extra__ = {"nope": {"choices": []}}
    with pytest.raises(TypeError, match="__alias_dict__"):
        class BadAlias(QueryParams):  # noqa: F841
            __alias_dict__ = {"nope": "x"}


def test_choices_reach_schema_and_docs(client):
    params = {p["name"]: p for p in client.get("/api/data/kosis/KosisProductTrade/schema").json()["params"]}
    assert params["flow"]["options"] == ["export", "import"] and params["category"]["multiple"] is True
    params = {p["name"]: p for p in client.app.openapi()["paths"]["/api/data/krx/StockList"]["get"]["parameters"]}
    assert params["asset_class"]["schema"]["choices"] == ["stock", "etf"]   # 표준 모델의 화면 힌트가 /docs 에도
