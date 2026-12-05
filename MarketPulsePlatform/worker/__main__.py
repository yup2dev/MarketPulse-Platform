"""MarketPulseFetcher.exe 진입점 — python -m MarketPulsePlatform.worker 와 같다.

창(콘솔)을 닫거나 화면의 '종료'를 누르면 끝난다. 이미 떠 있으면(8765 포트 사용 중) 알리고 끝난다.
"""
import asyncio
import logging
import sys
from logging.handlers import RotatingFileHandler

from aiohttp import web

from MarketPulsePlatform.worker import __version__, catalog, local_api, state
from MarketPulsePlatform.worker.link import Link


def setup_logging() -> None:
    # 한국어 Windows 콘솔(cp949)이 못 찍는 글자가 있어도 로그가 멈추지 않게
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    home = state.home()
    home.mkdir(parents=True, exist_ok=True)
    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stdout),
                                       RotatingFileHandler(home / "fetcher.log", maxBytes=1_000_000, backupCount=2, encoding="utf-8")]
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", handlers=handlers)
    logging.getLogger("aiohttp.access").setLevel(logging.WARNING)


async def main() -> int:
    log = logging.getLogger("MarketPulseFetcher")
    path = state.home() / "state.json"
    fetchers = catalog.local_fetchers()
    link = Link(state.State.load(path), path, fetchers)
    stopped = asyncio.Event()
    runner = web.AppRunner(local_api.make_app(link, stopped.set), access_log=None)
    await runner.setup()
    try:
        await web.TCPSite(runner, local_api.HOST, local_api.PORT).start()
    except OSError:
        log.error("127.0.0.1:%d 을 이미 쓰고 있습니다. Fetcher 가 이미 실행 중인지 확인하세요.", local_api.PORT)
        await runner.cleanup()
        return 1
    log.info("MarketPulse Fetcher %s - http://%s:%d (모델 %d개). 웹에 로그인하면 서버에 연결됩니다.",
             __version__, local_api.HOST, local_api.PORT, len(fetchers))
    task = asyncio.create_task(link.run_forever())
    try:
        await stopped.wait()
    finally:
        task.cancel()
        await runner.cleanup()
    log.info("종료합니다")
    return 0


def run() -> None:
    setup_logging()
    try:
        sys.exit(asyncio.run(main()))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    run()
