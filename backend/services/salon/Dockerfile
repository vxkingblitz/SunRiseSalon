FROM python:3.13.16-slim-bookworm@sha256:a1165e272e578941b84abc79e4ab38a0305cd12803a5c4247979ac7655f4d641 AS builder

COPY --from=ghcr.io/astral-sh/uv:0.12.24@sha256:3af4716e991d6956a41e573eab705d0ee08500cd829ed30293eb8472f372c65a /uv /usr/local/bin/uv

ENV UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy

WORKDIR /app

COPY pyproject.toml uv.lock .python-version ./

RUN uv sync --locked --no-dev --no-editable --compile-bytecode

FROM builder AS test

RUN uv sync --locked --no-editable
COPY app ./app
COPY tests ./tests
RUN .venv/bin/pytest --ignore=tests/test_checks.py --ignore=tests/test_smoke_guards.py --ignore=tests/test_target_guard.py && .venv/bin/ruff check . && .venv/bin/ruff format --check . && .venv/bin/mypy app

FROM python:3.13.16-slim-bookworm@sha256:a1165e272e578941b84abc79e4ab38a0305cd12803a5c4247979ac7655f4d641 AS runtime

ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

COPY --from=builder /app/.venv ./.venv
COPY app ./app
COPY migrations ./migrations
COPY alembic.ini pyproject.toml uv.lock ./

ARG APP_VERSION=bootstrap
LABEL org.opencontainers.image.revision=$APP_VERSION \
      org.opencontainers.image.source="https://github.com/vxkingblitz/SunRiseSalon"

USER 10001:10001

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
