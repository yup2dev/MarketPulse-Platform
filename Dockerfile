# MarketPulse Platform — API 서버 이미지 (AWS Lightsail · docker compose)
FROM python:3.11-slim AS builder

WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends build-essential \
    && rm -rf /var/lib/apt/lists/*

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# 의존성 먼저 (코드만 바뀌면 이 층은 캐시를 탄다) — 서버 런타임 extra 만. local(yfinance)은 사용자 PC 전용이라 넣지 않는다
COPY pyproject.toml ./
COPY MarketPulsePlatform/__init__.py MarketPulsePlatform/__init__.py
RUN pip install --upgrade pip setuptools wheel \
    && pip install ".[cache,backtest,krx,quant]" \
    && pip uninstall -y pythonproject

FROM python:3.11-slim

WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app

COPY MarketPulsePlatform ./MarketPulsePlatform

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=10s --start-period=20s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

CMD ["uvicorn", "MarketPulsePlatform.app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
