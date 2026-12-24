FROM ghcr.io/astral-sh/uv:0.12.8 AS uv

# uv and its cache stay in this stage; the image gets only the finished environment.
FROM python:3.13-slim AS build
WORKDIR /app
COPY --from=uv /uv /usr/local/bin/uv
COPY pyproject.toml uv.lock README.md LICENSE ./
COPY src ./src
COPY templates ./templates
RUN UV_PYTHON_DOWNLOADS=never uv sync --frozen --no-dev

FROM python:3.13-slim AS runtime

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    AIDOVOX_DATA_DIR=/data \
    AIDOVOX_WEB_BIND=0.0.0.0

RUN groupadd --system app && useradd --system --gid app --home-dir /app app
WORKDIR /app

COPY --from=build /app ./

RUN mkdir /data /asterisk-config && chown app:app /data /asterisk-config
USER app

EXPOSE 8000
CMD ["/app/.venv/bin/python", "-m", "aidovox"]
