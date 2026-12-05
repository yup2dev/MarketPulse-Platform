"""이 exe 가 실행할 수 있는 모델 — providers/models/<폴더> 의 Provider 에서 target=local 인 fetcher 를 모은다.

서버의 Registry(core.query)와 같은 규칙으로 폴더를 돈다. 서버는 hello 의 models 목록으로
'이 exe 가 이 모델을 아는가'(모르면 fetcher_outdated)를 판단한다.
"""
import importlib
import pkgutil
from typing import Iterator

from MarketPulsePlatform.core.abstract import Provider, Target
from MarketPulsePlatform.core.abstract.fetcher import Fetcher

PROVIDERS_PACKAGE = "MarketPulsePlatform.providers.models"


def providers(package: str = PROVIDERS_PACKAGE) -> Iterator[Provider]:
    pkg = importlib.import_module(package)
    for info in sorted(pkgutil.iter_modules(pkg.__path__), key=lambda i: i.name):
        if not info.ispkg or info.name.startswith("_"):
            continue
        module = importlib.import_module(f"{package}.{info.name}")
        yield from (v for v in vars(module).values() if isinstance(v, Provider))


def local_fetchers(package: str = PROVIDERS_PACKAGE) -> dict[str, type[Fetcher]]:
    """{"yahoo/EquityQuote": fetcher, …}"""
    return {f"{p.name}/{model}": fetcher
            for p in providers(package)
            for model, fetcher in sorted(p.fetcher_dict.items())
            if fetcher.target == Target.LOCAL}
