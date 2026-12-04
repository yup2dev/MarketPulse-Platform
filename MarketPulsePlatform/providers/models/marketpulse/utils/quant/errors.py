"""퀀트 · 백테스트 계산 오류 — 400 (bad_param). ValueError 이기도 해서 옮겨 온 계산 코드의 except ValueError 도 그대로 잡는다."""
from MarketPulsePlatform.core.common.errors import MpError


class StrategyError(MpError, ValueError):
    """잘못된 전략 정의 · 계산할 수 없는 조건."""

    status_code = 400
    code = "bad_param"


class PortfolioError(StrategyError):
    """잘못된 포트폴리오 정의."""
