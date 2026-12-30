"""Registry — provider 와 가공용 Data 를 모아 이름으로 찾는다. 등록 코드 없이 붙는다.

    providers/models/fred/__init__.py     fred_provider = Provider(name="fred", fetcher_dict={"FredSeries": …})
                                          ← 폴더 하나 = provider 하나. 경로는 /api/data/fred/FredSeries (등록 이름 그대로)
    providers/process_models/**/*.py      class PricePerformanceData(ProcessData)
                                          ← 이름 = 클래스 이름 - "Data". 경로는 /api/data/<원본 provider>/PricePerformance

폴더 · 파일을 만들면 끝이다 (pyproject · 목록 · 라우터를 고치지 않는다).
"""
import pkgutil
from importlib import import_module
from typing import Iterable, Iterator

from MarketPulsePlatform.core.abstract.fetcher import Fetcher
from MarketPulsePlatform.core.abstract.process import ProcessData
from MarketPulsePlatform.core.abstract.provider import Provider
from MarketPulsePlatform.core.common.errors import MpError, NotFoundError

#: provider 를 찾을 패키지
PROVIDERS_PACKAGE = "MarketPulsePlatform.providers.models"
#: 가공용 Data 를 찾을 패키지
PROCESS_PACKAGE = "MarketPulsePlatform.providers.process_models"


class Registry:
    def __init__(self) -> None:
        self._providers: dict[str, Provider] = {}
        self._processes: dict[str, type[ProcessData]] = {}

    def add_process(self, process: type[ProcessData]) -> None:
        name = process.__name__.removesuffix("Data")
        if name in self._processes:
            raise MpError(f"가공 이름이 겹칩니다: {name}")
        self._processes[name] = process

    def processes(self) -> dict[str, type[ProcessData]]:
        return dict(sorted(self._processes.items()))

    def process_source(self, provider: str, name: str) -> tuple[type[ProcessData], str]:
        """가공 이름 → (가공용 Data, 그 provider 에서 원본(__source__) 행을 주는 모델 이름). 없으면 NotFoundError."""
        process = self._processes.get(name)
        if process is None:
            raise NotFoundError(f"{provider} 에 없는 모델: {name}", provider=provider, model=name)
        found = [m for m, f in sorted(self.get(provider).fetcher_dict.items())
                 if isinstance(f.row_type(), type) and issubclass(f.row_type(), process.__source__)]
        if len(found) != 1:
            raise NotFoundError(f"{provider} 는 {name} 의 원본({process.__source__.__name__})을 "
                                f"{'주지 않습니다' if not found else '여러 모델로 줍니다: ' + ', '.join(found)}",
                                provider=provider, model=name)
        return process, found[0]

    def add(self, provider: Provider) -> None:
        if not isinstance(provider, Provider):
            raise MpError(f"Provider 가 아닙니다: {type(provider).__name__}")
        if provider.name in self._providers:
            raise MpError(f"provider 이름이 겹칩니다: {provider.name}")
        self._providers[provider.name] = provider

    def get(self, name: str) -> Provider:
        try:
            return self._providers[name]
        except KeyError:
            raise NotFoundError(f"없는 provider: {name}", provider=name) from None

    def fetcher(self, provider: str, model: str) -> type[Fetcher]:
        fetchers = self.get(provider).fetcher_dict
        if model not in fetchers:
            raise NotFoundError(f"{provider} 에 없는 모델: {model}", provider=provider, model=model)
        return fetchers[model]

    def providers(self) -> list[Provider]:
        return [self._providers[n] for n in sorted(self._providers)]

    def models(self) -> Iterator[tuple[str, str, type[Fetcher]]]:
        """(provider, 모델 이름, fetcher) 전부 — 이름 순."""
        for p in self.providers():
            for model in sorted(p.fetcher_dict):
                yield p.name, model, p.fetcher_dict[model]

    def all_credential_keys(self) -> list[str]:
        return [k for p in self.providers() for k in p.credential_keys]

    # ── 만들기 ──────────────────────────────────────────────
    @classmethod
    def from_package(cls, package: str = PROVIDERS_PACKAGE, process_package: str = PROCESS_PACKAGE,
                     *, include_closed: bool = True) -> "Registry":
        """package 의 하위 폴더마다 provider 하나 — 폴더의 __init__.py 에 정의된 Provider 를 모은다 (폴더 이름 순).

        Provider 가 없거나 둘 이상이면, 이름이 폴더 이름과 다르면 실패한다 — 조용히 빠지면 경로의 선택지가 사라진다.
        import 오류도 그대로 올린다. include_closed=False 면 Provider.closed 가 적힌 것을 뺀다 (앱이 이렇게 부른다).
        """
        registry = cls()
        pkg = import_module(package)
        for info in sorted(pkgutil.iter_modules(pkg.__path__), key=lambda i: i.name):
            if not info.ispkg or info.name.startswith("_"):
                continue
            module = import_module(f"{package}.{info.name}")
            found = [v for v in vars(module).values() if isinstance(v, Provider)]
            if len(found) != 1:
                raise MpError(f"{module.__name__}: Provider 가 하나여야 합니다 ({len(found)}개)")
            if found[0].name != info.name:
                raise MpError(f"{module.__name__}: provider 이름({found[0].name})이 폴더 이름({info.name})과 다릅니다")
            if include_closed or not found[0].closed:
                registry.add(found[0])
        if process_package:
            for process in _process_classes(process_package):
                registry.add_process(process)
        return registry

    @classmethod
    def from_targets(cls, targets: Iterable[str]) -> "Registry":
        """"모듈:이름" 목록에서 모은다 — 설치 없이 돌릴 때 · 테스트용."""
        registry = cls()
        for target in targets:
            module, _, attr = target.partition(":")
            registry.add(getattr(import_module(module), attr))
        return registry


def _process_classes(package: str) -> list[type[ProcessData]]:
    """package 아래 모듈에 정의된 ProcessData 하위 클래스 (모듈 · 이름 순). import 오류는 그대로 올린다."""
    pkg = import_module(package)
    found: list[type[ProcessData]] = []
    for info in sorted(pkgutil.walk_packages(pkg.__path__, prefix=f"{package}."), key=lambda i: i.name):
        module = import_module(info.name)
        found += [v for _, v in sorted(vars(module).items())
                  if isinstance(v, type) and issubclass(v, ProcessData) and v is not ProcessData and v.__module__ == module.__name__]
    return found
