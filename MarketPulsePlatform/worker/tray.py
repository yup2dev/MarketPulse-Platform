"""트레이 아이콘 — exe 는 콘솔 창 없이 알림 영역(시계 옆)에 뜬다.

아이콘은 메인 스레드에서 돈다(Windows 메시지 루프). 서버(127.0.0.1:8765 + 서버 연결)는 다른 스레드의 이벤트 루프에서 돈다.
  아이콘 클릭 · 'MarketPulse 열기'  웹을 연다
  '기록 폴더 열기'                  %APPDATA%\\MarketPulseFetcher (fetcher.log · state.json)
  '종료'                            서버를 멈추고 끝난다. 화면의 '종료'(/shutdown)로 끝나도 아이콘이 같이 사라진다
"""
from __future__ import annotations

import asyncio
import logging
import os
import sys
import threading
import webbrowser
from pathlib import Path
from typing import Any, Awaitable, Callable, Optional

from MarketPulsePlatform.worker import __version__, state

log = logging.getLogger("MarketPulseFetcher")

TITLE = "MarketPulse Fetcher"
WEB_URL = "https://finance.dns-co.kr"
POLL_SECONDS = 2.0

# main(on_ready) — 서버가 뜨면 on_ready(link, stop) 를 부르고, 끝나면 종료 코드를 돌려준다
Main = Callable[[Callable[[Any, Callable[[], None]], None]], Awaitable[int]]


def available() -> bool:
    try:
        import pystray  # noqa: F401
        from PIL import Image  # noqa: F401
    except Exception:  # 개발 환경에 없거나, 아이콘을 띄울 수 없는 환경
        return False
    return True


def status_text(link: Any) -> str:
    if link is None:
        return "시작하는 중…"
    s = link.status()
    if s["connected"]:
        return "서버에 연결됨"
    if not s["linked"]:
        return "웹 연동 꺼짐"
    if not s["logged_in"]:
        return "웹에 로그인하면 연결됩니다"
    return "서버에 연결하는 중…"


def icon_image():
    from PIL import Image, ImageDraw

    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2] / "packaging"))
    path = base / "marketpulse.ico"
    if path.exists():
        try:
            return Image.open(path)
        except OSError:
            pass
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))     # 아이콘 파일이 없을 때의 대체 그림
    ImageDraw.Draw(img).rounded_rectangle((4, 4, 60, 60), radius=12, fill=(37, 99, 235, 255))
    return img


def alert(message: str) -> None:
    log.error(message)
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, message, TITLE, 0x30 | 0x10000)  # 경고 · 맨 앞


def run(main: Main) -> int:
    import pystray

    ctx: dict[str, Any] = {"link": None, "stop": None, "code": 0}
    done = threading.Event()

    def open_web(*_: Any) -> None:
        webbrowser.open(WEB_URL)

    def open_logs(*_: Any) -> None:
        home = state.home()
        home.mkdir(parents=True, exist_ok=True)
        if sys.platform == "win32":
            os.startfile(home)  # noqa: S606 — 사용자 폴더를 탐색기로 연다
        else:
            webbrowser.open(home.as_uri())

    def quit_(icon: Any, *_: Any) -> None:
        if ctx["stop"]:
            ctx["stop"]()
        else:
            icon.stop()

    icon = pystray.Icon(
        "MarketPulseFetcher", icon_image(), f"{TITLE} {__version__}",
        menu=pystray.Menu(
            pystray.MenuItem(f"{TITLE} {__version__}", None, enabled=False),
            pystray.MenuItem(lambda _: status_text(ctx["link"]), None, enabled=False),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("MarketPulse 열기", open_web, default=True),
            pystray.MenuItem("기록 폴더 열기", open_logs),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("종료", quit_),
        ),
    )

    def serve() -> None:
        loop = asyncio.new_event_loop()

        def on_ready(link: Any, stop: Callable[[], None]) -> None:
            ctx["link"] = link
            ctx["stop"] = lambda: loop.call_soon_threadsafe(stop)

        try:
            ctx["code"] = loop.run_until_complete(main(on_ready))
        except Exception:
            log.exception("Fetcher 가 멈췄습니다")
            ctx["code"] = 1
        finally:
            loop.close()
            done.set()
            if ctx["code"] and ctx["link"] is None:
                alert("Fetcher 를 시작하지 못했습니다. 이미 실행 중인지 트레이(시계 옆)를 확인하세요.\n"
                      f"기록: {state.home() / 'fetcher.log'}")
            icon.stop()

    def watch(icon_: Any) -> None:
        # 상태 글자 · 마우스를 올렸을 때의 설명을 바뀔 때만 고친다
        last: Optional[str] = None
        while not done.wait(POLL_SECONDS if last else 0.2):
            text = status_text(ctx["link"])
            if text != last:
                last = text
                icon_.title = f"{TITLE} — {text}"
                icon_.update_menu()

    def setup(icon_: Any) -> None:
        icon_.visible = True
        threading.Thread(target=serve, name="fetcher-server", daemon=True).start()
        threading.Thread(target=watch, args=(icon_,), name="fetcher-tray", daemon=True).start()

    try:
        icon.run(setup=setup)
    except Exception:                   # 아이콘을 띄울 수 없으면(데스크톱 없는 세션) 서버만 돈다
        log.exception("트레이 아이콘을 띄우지 못했습니다. 아이콘 없이 계속합니다")
        if not done.is_set():
            threading.Thread(target=serve, daemon=True).start()
        done.wait()
    done.wait()
    return ctx["code"]
