FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /uvx /bin/

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_LINK_MODE=copy \
    PATH="/opt/venv/bin:$PATH" \
    PLAYWRIGHT_BROWSERS_PATH=/opt/playwright \
    TZ=Asia/Jerusalem

WORKDIR /app

# Dependencies first (cached layer); the venv lives outside /app so the dev bind-mount doesn't hide it.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project

# Headless Chromium renders the menu PDF. Playwright's Node needs libatomic.
RUN apt-get update && apt-get install -y --no-install-recommends libatomic1 \
    && playwright install --with-deps --only-shell chromium \
    && rm -rf /var/lib/apt/lists/*

COPY . .

# The server runs as this user (docker-compose.prod.yml).
RUN useradd --create-home --uid 1000 app && mkdir -p storage && chown app:app storage

EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
