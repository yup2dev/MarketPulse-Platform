"""이 PC 의 데이터 소스 키 — 본인 계좌 키(KIS appkey · appsecret · 계좌번호)처럼 서버에 두지 않는 키.

저장: 사용자 폴더의 keys.dat (Windows %APPDATA%\\MarketPulseFetcher). Windows 는 DPAPI(CryptProtectData)로 암호화해
      이 Windows 계정에서만 풀린다 — 파일을 다른 PC · 계정으로 복사해도 읽지 못한다. 그 밖의 OS 는 권한 600 평문.
읽기: 저장한 값 → 환경 변수(KIS_APPKEY …) 순. 이름 규칙은 서버와 같다: "<provider>_<credential>".
쓰는 곳: runner 가 요청마다 그 provider 의 키만 골라 fetcher 에 넘긴다. 서버로는 보내지 않는다 (link 는 키를 모른다).
화면: local_api 의 /keys — 어떤 키가 있는지(값은 가림)만 돌려주고, 저장 · 지우기를 받는다.
"""
import ctypes
import json
import os
import sys
import threading
from pathlib import Path
from typing import Mapping, Optional

#: 화면에서 넣을 수 있는 키 — provider → (칸, 비밀인가)
FIELDS: dict[str, tuple[tuple[str, bool], ...]] = {
    "kis": (("appkey", True), ("appsecret", True), ("account", False), ("env", False)),
}


# ── Windows DPAPI ────────────────────────────────────────
class _Blob(ctypes.Structure):
    _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _blob(data: bytes) -> _Blob:
    buf = ctypes.create_string_buffer(data, len(data))
    return _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))


def _dpapi(data: bytes, protect: bool) -> bytes:
    crypt32, kernel32 = ctypes.windll.crypt32, ctypes.windll.kernel32   # type: ignore[attr-defined]
    src, out = _blob(data), _Blob()
    fn = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    ok = fn(ctypes.byref(src), None, None, None, None, 0x01, ctypes.byref(out))   # 0x01 = UI 없이
    if not ok:
        raise OSError("DPAPI 실패")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        kernel32.LocalFree(out.pbData)


def protect(data: bytes) -> bytes:
    return _dpapi(data, True) if sys.platform == "win32" else data


def unprotect(data: bytes) -> bytes:
    return _dpapi(data, False) if sys.platform == "win32" else data


# ── 저장소 ──────────────────────────────────────────────
class KeyStore:
    def __init__(self, path: Path, environ: Optional[Mapping[str, str]] = None) -> None:
        self.path = path
        self.environ = os.environ if environ is None else environ
        self._lock = threading.Lock()

    def _load(self) -> dict[str, str]:
        try:
            raw = json.loads(unprotect(self.path.read_bytes()).decode("utf-8"))
        except (OSError, ValueError):
            return {}
        return {str(k): str(v) for k, v in raw.items() if v} if isinstance(raw, dict) else {}

    def _save(self, values: dict[str, str]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_bytes(protect(json.dumps(values).encode("utf-8")))
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        tmp.replace(self.path)

    def credentials(self, provider: str) -> dict[str, str]:
        """그 provider 의 키만 — 저장한 값이 환경 변수를 이긴다."""
        prefix = f"{provider}_"
        found = {k.lower(): v for k, v in self.environ.items() if k.lower().startswith(prefix) and v}
        with self._lock:
            found.update({k: v for k, v in self._load().items() if k.startswith(prefix)})
        return found

    def set(self, provider: str, values: Mapping[str, Optional[str]]) -> None:
        """값이 빈 칸은 지운다. FIELDS 에 없는 칸은 받지 않는다."""
        allowed = {name for name, _ in FIELDS.get(provider, ())}
        bad = set(values) - allowed
        if bad:
            raise ValueError(f"모르는 키 칸: {sorted(bad)}")
        with self._lock:
            stored = self._load()
            for name, value in values.items():
                key = f"{provider}_{name}"
                if value is None or not str(value).strip():
                    stored.pop(key, None)
                else:
                    stored[key] = str(value).strip()
            self._save(stored)

    def clear(self, provider: str) -> None:
        with self._lock:
            stored = {k: v for k, v in self._load().items() if not k.startswith(f"{provider}_")}
            self._save(stored)

    def status(self) -> dict[str, dict[str, Optional[str]]]:
        """화면용 — 비밀 칸은 앞 4글자만, 계좌번호는 가운데를 가린다. 값 전체는 내보내지 않는다."""
        out: dict[str, dict[str, Optional[str]]] = {}
        for provider, fields in FIELDS.items():
            creds = self.credentials(provider)
            row: dict[str, Optional[str]] = {}
            for name, secret in fields:
                v = creds.get(f"{provider}_{name}")
                row[name] = None if not v else mask(v, secret, name)
            out[provider] = row
        return out


def mask(value: str, secret: bool, name: str = "") -> str:
    if name == "account":
        digits = "".join(ch for ch in value if ch.isdigit())
        return f"{digits[:4]}****-{digits[8:]}" if len(digits) == 10 else "****"
    if secret:
        return value[:4] + "…" if len(value) > 8 else "****"
    return value
