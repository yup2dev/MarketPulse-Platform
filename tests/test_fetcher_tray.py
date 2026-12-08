"""Fetcher 트레이 — 상태 글자, 그리고 종료가 아이콘과 서버 양쪽으로 이어지는가 (pystray 는 가짜로)."""
import asyncio
import sys
import threading
import types

import pytest

from MarketPulsePlatform.worker import tray


class FakeLink:
    def __init__(self, **status):
        self._status = {"linked": True, "connected": False, "logged_in": True, "backend": "https://api.example.com", **status}

    def status(self):
        return self._status


@pytest.mark.parametrize("link, text", [
    (None, "시작하는 중…"),
    (FakeLink(connected=True), "서버에 연결됨"),
    (FakeLink(linked=False), "웹 연동 꺼짐"),
    (FakeLink(logged_in=False), "웹에 로그인하면 연결됩니다"),
    (FakeLink(), "서버에 연결하는 중…"),
])
def test_status_text(link, text):
    assert tray.status_text(link) == text


@pytest.fixture
def fake_pystray(monkeypatch):
    icons = []

    class Icon:
        def __init__(self, name, image, title, menu):
            self.title, self.menu, self.visible = title, menu, False
            self._stopped = threading.Event()
            icons.append(self)

        def run(self, setup):
            setup(self)
            self._stopped.wait(5)

        def stop(self):
            self._stopped.set()

        def update_menu(self):
            pass

    class MenuItem:
        def __init__(self, text, action, enabled=True, default=False):
            self.text, self.action = text, action

    class Menu:
        SEPARATOR = object()

        def __init__(self, *items):
            self.items = items

    monkeypatch.setitem(sys.modules, "pystray", types.SimpleNamespace(Icon=Icon, MenuItem=MenuItem, Menu=Menu))
    monkeypatch.setattr(tray, "alert", lambda message: icons.append(("alert", message)))
    monkeypatch.setattr(tray, "icon_image", lambda: None)     # CI(서버 의존성)에는 Pillow 가 없다
    return icons


def _item(icon, text):
    return next(i for i in icon.menu.items if getattr(i, "text", None) == text)


def test_quit_from_tray_stops_the_server(fake_pystray):
    async def main(on_ready):
        stopped = asyncio.Event()
        on_ready(FakeLink(connected=True), stopped.set)
        await stopped.wait()
        return 0

    def click_quit():
        for _ in range(50):
            if fake_pystray and fake_pystray[0].title.endswith("서버에 연결됨"):
                break
            threading.Event().wait(0.1)
        icon = fake_pystray[0]
        _item(icon, "종료").action(icon)

    threading.Thread(target=click_quit, daemon=True).start()
    assert tray.run(main) == 0
    assert fake_pystray[0].visible


def test_server_shutdown_removes_the_icon(fake_pystray):
    async def main(on_ready):                    # 화면의 '종료'(/shutdown) 처럼 서버가 먼저 끝난다
        on_ready(FakeLink(), lambda: None)
        return 0

    assert tray.run(main) == 0
    assert fake_pystray[0]._stopped.is_set()


def test_port_in_use_alerts_and_exits(fake_pystray):
    async def main(on_ready):                    # on_ready 전에 1 — 8765 를 이미 쓰고 있다
        return 1

    assert tray.run(main) == 1
    assert any(isinstance(x, tuple) and x[0] == "alert" for x in fake_pystray)
