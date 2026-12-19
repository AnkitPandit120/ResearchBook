FROM node:22-bookworm-slim AS frontend
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-fund --no-audit
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim-bookworm
ARG VERSION=dev
LABEL org.opencontainers.image.title="ResearchBook" \
      org.opencontainers.image.description="Local NotebookLM alternative: chat with your PDFs, Word, slides and web pages with citations." \
      org.opencontainers.image.source="https://github.com/researchbook-team/ResearchBook" \
      org.opencontainers.image.url="https://github.com/researchbook-team/ResearchBook" \
      org.opencontainers.image.licenses="MIT" \
      org.opencontainers.image.version="${VERSION}"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONUTF8=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PATH="/opt/venv/bin:${PATH}" \
    RESEARCHBOOK_HOME=/data \
    RESEARCHBOOK_NO_CLEANUP=1 \
    HOST=0.0.0.0 \
    PORT=8000

RUN groupadd --system --gid 10001 app \
 && useradd --system --uid 10001 --gid app --home-dir /data --shell /usr/sbin/nologin app \
 && python -m venv /opt/venv \
 && mkdir -p /data \
 && chown -R app:app /opt/venv /data

WORKDIR /app/backend
COPY --chown=app:app backend/requirements.txt backend/requirements-embed.txt ./
RUN su app -s /bin/sh -c "/opt/venv/bin/pip install --no-cache-dir -r requirements.txt"
COPY --chown=app:app backend/models.json backend/.env.example ./
COPY --chown=app:app backend/app ./app
COPY --chown=app:app --from=frontend /src/frontend/dist /app/frontend/dist

USER app
VOLUME ["/data"]
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4).status == 200 else 1)"
CMD ["python", "-m", "app"]
