FROM python:3.12.10-slim-bookworm

COPY --from=ghcr.io/astral-sh/uv:0.12.17 /uv /bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1 \
    NB_SIM_REPORTS_DIR=/app/reports

WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project \
    && useradd --system --no-create-home nbsim

COPY --chown=nbsim:nbsim northbound_sim ./northbound_sim

USER nbsim
EXPOSE 8001

HEALTHCHECK --interval=10s --timeout=5s --start-period=120s --retries=5 \
    CMD ["/app/.venv/bin/python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8001/health')"]

CMD ["/app/.venv/bin/uvicorn", "northbound_sim.main:app_factory", "--factory", "--host", "0.0.0.0", "--port", "8001"]
