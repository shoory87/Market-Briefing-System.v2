FROM ghcr.io/astral-sh/uv:0.12.5@sha256:db2d5999728c5837e1bf9ba278ee6b05cef1e95e82a20e27b0c915cb4478b9d7 AS uv
FROM python:3.11.16-slim@sha256:ff05d1a05204fb9f7444c435db8e8ec104e587a413280dc9ffc27a4797554182

COPY --from=uv /uv /uvx /bin/

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APP_ENV=cloud \
    TIMEZONE=Asia/Seoul \
    OUTPUT_DIR=/workspace/outputs \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON_DOWNLOADS=never \
    PATH="/opt/venv/bin:$PATH"

WORKDIR /app

COPY pyproject.toml uv.lock README.md AGENTS.md ./
RUN uv sync --frozen --no-editable --no-dev --no-install-project --no-build

COPY market_briefing ./market_briefing
COPY configs ./configs
COPY docs ./docs
COPY fixtures ./fixtures
COPY samples ./samples
COPY schemas ./schemas

RUN useradd --create-home --uid 10001 appuser \
    && mkdir -p /workspace/outputs \
    && chown -R appuser:appuser /workspace /app

USER appuser

ENTRYPOINT ["python", "-m", "market_briefing.subscriber_runtime"]
