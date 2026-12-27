r"""토큰 · 백엔드 · 웹 연동 스위치 — 이 PC 사용자 폴더의 state.json (Windows %APPDATA%\MarketPulseFetcher).

토큰은 로그인한 화면이 넣어 준 fetcher 토큰이다 (데이터 소스 키가 아니다). 이 PC 의 모든 탭이 공유한다.
"""
import json
import os
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Optional


def home() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / "MarketPulseFetcher"


@dataclass
class State:
    token: Optional[str] = None
    backend: Optional[str] = None
    linked: bool = True

    @classmethod
    def load(cls, path: Path) -> "State":
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        return cls(token=raw.get("token") or None, backend=raw.get("backend") or None, linked=raw.get("linked", True) is not False)

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(self)), encoding="utf-8")
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        tmp.replace(path)
