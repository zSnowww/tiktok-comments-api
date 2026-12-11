# Changelog

## 0.2.0 — 2026-12-11
- Reescritura como proyecto por capas: FastAPI + dominio/servicios/providers.
- Tests sin red (provider falso), ruff, pre-commit con gitleaks, CI en GitHub.
- Semáforo de concurrencia, timeout por extracción, request-id y logs.
- Dockerfile con usuario sin privilegios, healthcheck y límites en compose.

## 0.1.0 — 2026-12-11
- Primera versión: servidor stdlib de un solo archivo, providers TikTokApi y Apify.
