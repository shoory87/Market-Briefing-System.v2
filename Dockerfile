FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APP_ENV=cloud \
    TIMEZONE=Asia/Seoul \
    OUTPUT_DIR=/workspace/outputs

WORKDIR /app

COPY pyproject.toml README.md AGENTS.md ./
COPY market_briefing ./market_briefing
COPY configs ./configs
COPY docs ./docs
COPY fixtures ./fixtures
COPY samples ./samples
COPY schemas ./schemas

RUN python -m pip install --no-cache-dir --upgrade pip \
    && python -m pip install --no-cache-dir .

RUN useradd --create-home --uid 10001 appuser \
    && mkdir -p /workspace/outputs \
    && chown -R appuser:appuser /workspace /app

USER appuser

ENTRYPOINT ["python", "-m", "market_briefing.subscriber_runtime"]
