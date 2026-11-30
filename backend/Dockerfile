# Two targets (decision 0016):
#   base   - the API image (no browser)
#   worker - adds headless Chromium for the JavaScript-page fallback
# Browser install comes before `COPY . .` so code edits don't reinstall Chromium.

FROM python:3.12-slim AS deps

COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /uvx /bin/
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv PATH="/opt/venv/bin:$PATH"

WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project
RUN useradd --create-home app


FROM deps AS base

COPY . .
USER app
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]


FROM deps AS worker

ENV PLAYWRIGHT_BROWSERS_PATH=/ms-playwright
# Playwright's bundled Node needs libatomic1 before it can run the installer.
RUN apt-get update && apt-get install -y --no-install-recommends libatomic1 \
    && playwright install --with-deps --only-shell chromium \
    && chmod -R a+rX /ms-playwright \
    && rm -rf /var/lib/apt/lists/*
COPY . .
USER app
CMD ["celery", "-A", "app.worker", "worker", "--loglevel=info", "--concurrency=1"]
