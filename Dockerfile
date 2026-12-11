FROM node:25-alpine AS frontend
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/index.html frontend/tsconfig.json frontend/vite.config.ts ./
COPY frontend/src ./src
COPY frontend/public ./public
RUN npm run build


FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PSC_DATA_DIR=/data \
    PSC_MODEL_DIR=/models

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pyproject.toml MANIFEST.in README.md README.fa.md LICENSE ./
COPY src ./src
COPY --from=frontend /app/src/persian_subtitles_creator/static ./src/persian_subtitles_creator/static
RUN pip install .

RUN useradd --create-home --uid 10001 psub \
    && mkdir -p /data /models \
    && chown -R psub:psub /data /models

USER psub
EXPOSE 8000
VOLUME ["/data", "/models"]
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=3)"]

CMD ["psub", "serve", "--host", "0.0.0.0", "--port", "8000"]
