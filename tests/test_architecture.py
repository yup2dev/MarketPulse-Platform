"""층 규칙 — import 방향을 코드로 지킨다 (MarketPulsePlatform/__init__.py 의 그림).

    core.common  ←  core.abstract  ←  core.query  ←  app
    providers    →  core.common · core.abstract 만
    worker       →  core.common · core.abstract · providers 만 (exe 에 FastAPI 가 실리지 않게)
"""
import ast
import pathlib
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
PKG = "MarketPulsePlatform"

#: 패키지 → import 하면 안 되는 패키지
FORBIDDEN = {
    "core.common": ["core.abstract", "core.query", "providers", "app", "worker"],
    "core.abstract": ["core.query", "core.standard_models", "providers", "app", "worker"],
    "core.standard_models": ["core.query", "providers", "app", "worker"],
    "core.query": ["providers", "app", "worker"],
    "providers": ["core.query", "app", "worker"],
    "worker": ["core.query", "app"],
}


def _imports(path: pathlib.Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names += [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.append(node.module)
            # from MarketPulsePlatform.core import X — facade 를 거쳐 다른 층 이름을 가져오는 것도 본다
            if node.module == f"{PKG}.core":
                names += [f"{PKG}.core.{_facade_layer(a.name)}" for a in node.names]
    return names


def _facade_layer(name: str) -> str:
    import MarketPulsePlatform.core as core

    return core._WHERE.get(name, "?")


@pytest.mark.parametrize("package", sorted(FORBIDDEN))
def test_layer_imports(package):
    base = ROOT / PKG / package.replace(".", "/")
    banned = [f"{PKG}.{b}" for b in FORBIDDEN[package]]
    bad = [
        f"{f.relative_to(ROOT)}: {name}"
        for f in base.rglob("*.py")
        for name in _imports(f)
        if any(name == b or name.startswith(b + ".") for b in banned)
    ]
    assert not bad, "층 규칙 위반:\n" + "\n".join(bad)


def test_providers_load_without_fastapi():
    """provider(=exe 에 실리는 코드)를 불러도 FastAPI · core.query 가 따라오지 않는다."""
    code = (
        "import sys\n"
        "import MarketPulsePlatform.providers.models.fred, MarketPulsePlatform.providers.models.yahoo\n"
        "bad = [m for m in ('fastapi', 'MarketPulsePlatform.core.query', 'yfinance') if m in sys.modules]\n"
        "print(','.join(bad))\n"
    )
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, check=True)
    assert out.stdout.strip() == ""
