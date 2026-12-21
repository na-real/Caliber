# Multi-stage production Dockerfile for Caliber API (non-root, Gunicorn WSGI)
FROM python:3.13-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /build

COPY requirements.lock.txt requirements-prod.txt ./
RUN pip wheel --wheel-dir=/wheels -r requirements-prod.txt


FROM python:3.13-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PORT=5050

# Create an unprivileged system user and group (no login shell).
RUN groupadd --system caliber && useradd --system --gid caliber --no-create-home --shell /usr/sbin/nologin caliber

WORKDIR /app

COPY --from=builder /wheels /wheels
COPY requirements.lock.txt requirements-prod.txt ./
RUN pip install --no-index --find-links=/wheels -r requirements-prod.txt \
    && rm -rf /wheels

# Copy only runtime artifacts required by the API.
COPY api/ ./api/
COPY sql/ ./sql/
COPY data/marketing_analytics.db ./data/marketing_analytics.db
COPY web/src/data/analytics.json ./web/src/data/analytics.json
COPY gunicorn.conf.py ./gunicorn.conf.py

RUN chown -R caliber:caliber /app

USER caliber

EXPOSE 5050

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:5050/api/health', timeout=3)" || exit 1

CMD ["gunicorn", "--config", "gunicorn.conf.py", "api.app:app"]
