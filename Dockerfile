# syntax=docker/dockerfile:1
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    HOST=0.0.0.0 \
    PORT=8087 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright

WORKDIR /app

# libatomic1: lo necesita el driver de Playwright antes de instalar deps.
# El resto de librerías del navegador las pone `playwright install --with-deps`.
COPY pyproject.toml README.md ./
COPY src ./src
RUN apt-get update && apt-get install -y --no-install-recommends libatomic1 curl \
 && pip install . \
 && python -m playwright install --with-deps chromium \
 && rm -rf /var/lib/apt/lists/*

# Usuario sin privilegios: el navegador no corre como root.
RUN useradd --create-home appuser && chown -R appuser:appuser /app "$PLAYWRIGHT_BROWSERS_PATH"
USER appuser
ENV HOME=/home/appuser

EXPOSE 8087
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8087/health || exit 1

CMD ["python", "-m", "tiktok_comments_api.main"]
