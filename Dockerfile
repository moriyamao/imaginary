# Production image for the triage API and web page (contract v1.5). Build: docker build -t imaginary .
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Runtime dependencies only (no pytest); every line is pinned.
COPY requirements.txt .
RUN python -m pip install -r requirements.txt

# Only what the server reads at runtime.
COPY api/__init__.py api/main.py api/model.py api/
COPY ml/__init__.py ml/explain.py ml/
COPY ml/artifacts/ ml/artifacts/
COPY docs/contract-labels.json docs/routing.json docs/
COPY web/ web/

# Run as an unprivileged user; feedback (if enabled) is the only thing it writes.
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin app \
    && mkdir -p data/feedback && chown -R app:app data
USER app

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
    CMD python -c "import json, os, urllib.request; r = urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\", \"8000\")}/health', timeout=4); exit(0 if json.load(r)['model_loaded'] else 1)"

# Hosts such as Render, Cloud Run and Fly set PORT; default 8000.
CMD ["sh", "-c", "exec uvicorn api.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
