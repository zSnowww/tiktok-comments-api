# Changelog

## 0.3.0 — 2026-12-14
- Proveedor propio `browser` con Camoufox: captura la paginación y las respuestas de TikTok.
- `auto` combina por ID la extracción directa con los proveedores de respaldo cuando queda parcial.
- Interfaz web en `/app` para trabajos asíncronos y descargas JSON/CSV.
- Reintentos de sesión, deduplicación, pruebas y capas Docker optimizadas.

## 0.2.0 — 2026-12-11
- Reescritura como proyecto por capas: FastAPI + dominio/servicios/providers.
- Tests sin red (provider falso), ruff, pre-commit con gitleaks, CI en GitHub.
- Semáforo de concurrencia, timeout por extracción, request-id y logs.
- Dockerfile con usuario sin privilegios, healthcheck y límites en compose.

## 0.1.0 — 2026-12-11
- Primera versión: servidor stdlib de un solo archivo, providers TikTokApi y Apify.
