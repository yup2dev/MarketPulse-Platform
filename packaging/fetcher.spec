# -*- mode: python -*-
# MarketPulseFetcher.exe — 사용자 PC 의 로컬 Fetcher (MarketPulsePlatform/worker). 창 없이 트레이 아이콘으로 뜬다 (worker/tray.py).
#   pip install ".[local]" pyinstaller
#   pyinstaller packaging/fetcher.spec --distpath dist --workpath build/pyinstaller
# providers 는 폴더를 돌며 import 하므로(worker/catalog.py) 하위 모듈을 전부 싣는다.
# 서버 전용(app · core.query · FastAPI)은 싣지 않는다.
from PyInstaller.utils.hooks import collect_all, collect_submodules

hidden = []
for pkg in ("MarketPulsePlatform.worker", "MarketPulsePlatform.core.common", "MarketPulsePlatform.core.abstract",
            "MarketPulsePlatform.core.standard_models", "MarketPulsePlatform.providers"):
    hidden += collect_submodules(pkg)
hidden += collect_submodules("pystray")
datas, binaries = [(SPECPATH + "/marketpulse.ico", ".")], []   # 트레이 아이콘 그림 (tray.icon_image)
for pkg in ("yfinance", "curl_cffi"):
    d, b, h = collect_all(pkg)
    datas += d; binaries += b; hidden += h

a = Analysis(
    [SPECPATH + "/fetcher_main.py"],
    pathex=[SPECPATH + "/.."],
    datas=datas,
    binaries=binaries,
    hiddenimports=hidden,
    excludes=["fastapi", "starlette", "uvicorn", "MarketPulsePlatform.app", "MarketPulsePlatform.core.query",
              "tkinter", "matplotlib", "IPython", "pytest"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, a.binaries, a.datas, [],
    name="MarketPulseFetcher",
    icon=SPECPATH + "/marketpulse.ico",   # web/public/favicon.svg 의 앱 아이콘 (16~256px)
    console=False,                        # 트레이 앱 — 기록은 %APPDATA%\MarketPulseFetcheretcher.log
    upx=False,
)
