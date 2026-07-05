# syntax=docker/dockerfile:1

########################################################################
# Builder — install dependencies into an isolated prefix with uv
########################################################################
FROM python:3.14.2-slim AS builder

# uv: fast, reproducible dependency installs.
# Pin the uv release for reproducible builds (bump deliberately).
COPY --from=ghcr.io/astral-sh/uv:0.9.6 /uv /uvx /bin/

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1

WORKDIR /app

# Install deps into /opt/venv first for better layer caching.
ENV UV_PROJECT_ENVIRONMENT=/opt/venv
COPY requirements.txt ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv venv /opt/venv --python 3.14.2 && \
    uv pip install --python /opt/venv -r requirements.txt

########################################################################
# Runtime — slim image with only the app and its virtualenv
########################################################################
FROM python:3.14.2-slim AS runtime

LABEL org.opencontainers.image.title="Privacy-Preserving Financial Data Consortium" \
      org.opencontainers.image.description="FastAPI demo: cross-bank fraud detection over an anonymous graph with PSI, HE, and DP." \
      org.opencontainers.image.licenses="MIT" \
      org.opencontainers.image.source="https://github.com/"

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH="/opt/venv/bin:$PATH" \
    HOST=0.0.0.0 \
    PORT=8000

WORKDIR /app

# Copy the pre-built virtualenv from the builder stage.
COPY --from=builder /opt/venv /opt/venv

# Copy the application source.
COPY . .

# Create a non-root user and the runtime data directory it owns.
# The `data/` dir holds the SQLite db, HE keys, and snapshots — mount a
# volume here to persist state across container restarts.
# The app also writes generated datasets under demo/datasets/, so that
# directory must be writable by the non-root user as well.
RUN useradd --create-home --uid 10001 appuser && \
    mkdir -p /app/data /app/demo/datasets && \
    chown -R appuser:appuser /app/data /app/demo/datasets
USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://localhost:8000/health').status==200 else 1)"

# Bind to 0.0.0.0 so the port is reachable from outside the container.
CMD ["sh", "-c", "uvicorn main:app --host ${HOST} --port ${PORT}"]
