FROM python:3.12.10-slim-bookworm

COPY --from=ghcr.io/astral-sh/uv:0.12.17 /uv /bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    REPORTS_DIR=/app/reports

WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project \
    && useradd --system --no-create-home mock

COPY --chown=mock:mock mock_fusionsolar ./mock_fusionsolar
COPY --chown=mock:mock ui ./ui

USER mock
EXPOSE 8001

HEALTHCHECK --interval=10s --timeout=5s --retries=5 \
    CMD ["/app/.venv/bin/python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8001/api/v1/health')"]

CMD ["/app/.venv/bin/uvicorn", "mock_fusionsolar.main:app", "--host", "0.0.0.0", "--port", "8001"]
