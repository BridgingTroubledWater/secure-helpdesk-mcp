# Build from the repo root: docker build -f server/Dockerfile .
FROM ghcr.io/astral-sh/uv:0.13-python3.12-trixie-slim AS build
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=0
WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY backend/pyproject.toml backend/
COPY server/pyproject.toml server/
RUN uv sync --frozen --no-dev --package helpdesk-mcp --no-install-workspace
COPY server/src server/src
RUN uv sync --frozen --no-dev --package helpdesk-mcp --no-editable

FROM python:3.12-slim-trixie
RUN useradd --system --uid 10001 --home-dir /app app
WORKDIR /app
COPY --from=build /app/.venv /app/.venv
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1
USER app
EXPOSE 8000
CMD ["helpdesk-mcp"]
