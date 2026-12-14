# syntax=docker/dockerfile:1
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    HOST=0.0.0.0 \
    PORT=8087 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright

WORKDIR /app

# Capa de dependencias: solo se invalida si cambia pyproject.toml.
# Se instala con un paquete stub para que hatchling resuelva las deps
# sin copiar todavía el código fuente.
COPY pyproject.toml README.md ./
RUN apt-get update && apt-get install -y --no-install-recommends libatomic1 curl \
 && mkdir -p src/tiktok_comments_api && touch src/tiktok_comments_api/__init__.py \
 && pip install . \
 && python -m playwright install --with-deps chromium \
 && python -m playwright install-deps firefox \
 && rm -rf /var/lib/apt/lists/* src

# Usuario sin privilegios: el navegador no corre como root.
RUN useradd --create-home appuser && chown -R appuser:appuser /app "$PLAYWRIGHT_BROWSERS_PATH"
USER appuser
ENV HOME=/home/appuser
RUN python -m camoufox fetch official/159.0-beta.43

# El navegador pesado queda en caché cuando solo cambia el código.
USER root
COPY src ./src
RUN pip install --no-deps --force-reinstall .
USER appuser

EXPOSE 8087
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8087/health || exit 1

CMD ["python", "-m", "tiktok_comments_api.main"]
