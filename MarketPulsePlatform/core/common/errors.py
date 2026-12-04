"""오류 · 경고 타입.

모든 오류는 MpError 하나에서 갈라진다.
  status_code  HTTP 응답 코드로 그대로 쓴다
  code         화면이 안내 문구를 고르는 기계용 이름 (missing_key · fetcher_offline …). 화면은 status 가 아니라 code 로 분기한다

응답 본문: {"detail": {"code": ..., "message": ..., <detail>...}}
"""
from typing import Any, Optional

from pydantic import BaseModel


class MpError(Exception):
    """플랫폼 공통 오류."""

    status_code: int = 400
    code: str = "bad_request"

    def __init__(self, message: str, *, status_code: Optional[int] = None, code: Optional[str] = None, **detail: Any) -> None:
        super().__init__(message)
        self.message = message
        if status_code is not None:
            self.status_code = status_code
        if code is not None:
            self.code = code
        self.detail = detail

    def to_body(self) -> dict[str, Any]:
        """HTTP 응답 본문 — {"code": ..., "message": ..., <detail>...}."""
        return {"code": self.code, "message": self.message, **self.detail}


# ── 요청 쪽 (4xx) ──────────────────────────────────────────
class InvalidParamsError(MpError):
    """파라미터가 모델과 맞지 않는다."""

    status_code = 422
    code = "invalid_params"


class NotFoundError(MpError):
    """없는 provider · 모델."""

    status_code = 404
    code = "not_found"


class EmptyDataError(MpError):
    """조회는 됐지만 행이 없다."""

    status_code = 404
    code = "empty_data"

    def __init__(self, message: str = "데이터가 없습니다.", **detail: Any) -> None:
        super().__init__(message, **detail)


class UnauthorizedError(MpError):
    """데이터 소스가 키를 거부했다 (401/403)."""

    status_code = 401
    code = "unauthorized"


class RateLimitError(MpError):
    """데이터 소스의 호출 한도에 걸렸다 — 잠시 뒤 다시."""

    status_code = 429
    code = "rate_limited"


class MissingCredentialError(MpError):
    """필요한 키가 등록되지 않았다 — 화면은 '키 등록' 안내를 띄운다."""

    status_code = 424
    code = "missing_key"

    def __init__(self, provider: str, missing: list[str]) -> None:
        super().__init__(f"{provider} 키가 없습니다: {', '.join(missing)}", provider=provider, missing=missing)


# ── 서버 쪽 (5xx) ──────────────────────────────────────────
class ProcessingError(MpError):
    """받아 온 데이터를 계산 · 변환하다 실패했다 — 우리 코드의 문제."""

    status_code = 500
    code = "processing_error"


class UpstreamError(MpError):
    """데이터 소스가 실패했다."""

    status_code = 502
    code = "upstream_error"


class ServiceUnavailableError(MpError):
    """조회를 실행할 곳이 지금 없다 (로컬 Fetcher · DB)."""

    status_code = 503
    code = "unavailable"


class FetcherOfflineError(ServiceUnavailableError):
    """이 사용자의 로컬 Fetcher(exe)가 연결돼 있지 않다 — 화면은 'Fetcher 실행' 안내를 띄운다."""

    code = "fetcher_offline"

    def __init__(self, provider: str, model: str, reason: str = "로컬 Fetcher 가 실행 중이 아닙니다.") -> None:
        super().__init__(reason, provider=provider, model=model)


class FetcherTimeoutError(ServiceUnavailableError):
    """로컬 Fetcher 가 제한 시간 안에 답하지 않았다."""

    code = "fetcher_timeout"


class FetcherOutdatedError(ServiceUnavailableError):
    """로컬 Fetcher 가 이 모델을 모르는 옛 버전이다 — 화면은 '업데이트' 안내를 띄운다."""

    code = "fetcher_outdated"


class MpWarning(BaseModel):
    """응답에 실어 보내는 경고 한 줄."""

    category: str = "MpWarning"
    message: str
