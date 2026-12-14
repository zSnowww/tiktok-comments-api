# tiktok-comments-api

API HTTP para extraer comentarios y respuestas de un video público
de TikTok, en JSON o CSV. FastAPI, arquitectura por capas, providers
intercambiables. Detalle de diseño y ruta de escalado en
[`docs/architecture.md`](docs/architecture.md).

## Por qué no la API oficial
TikTok no ofrece acceso general sin aprobación a comentarios de videos ajenos.
La **Research API** requiere acceso aprobado. Esta API usa cuatro motores:

1. **`browser` (gratis, propio, primero en `auto`)** — Camoufox abre la página
   oficial de TikTok y captura las respuestas de sus solicitudes firmadas de
   comentarios y respuestas. Pagina al desplazarse. Puede quedar parcial si
   TikTok no muestra todos los comentarios al navegador.
2. **`tikwm` (gratis, respaldo)** — API pública de TikWM. `auto` la prueba
   cuando el navegador queda parcial y une los registros faltantes por ID.
3. **`tiktokapi` (gratis, respaldo adicional)** — Chromium headless + librería
   [TikTokApi](https://github.com/davidteather/tiktok-api); pagina comentarios
   y respuestas hasta agotar. Funciona mejor desde IP residencial.
4. **`apify` (respaldo pago)** — actor `clockworks/tiktok-comments-scraper`.
   Solo se activa si defines `APIFY_TOKEN`.

> Extraer datos automatizadamente va contra los Términos de TikTok. Úsalo con
> moderación, sobre videos públicos, y no publiques listas de comentaristas.

## Correr con Docker (recomendado)
```bash
docker compose up -d --build
curl http://localhost:8087/health
```
Para activar el respaldo de Apify o un proxy, copia `.env.example` a `.env`,
completa `APIFY_TOKEN` o `TIKTOK_PROXY` y vuelve a ejecutar `docker compose up -d`.
El archivo `.env` debe permanecer fuera del control de versiones.

## Desarrollo local
```bash
make install     # venv + dependencias + Chromium y Camoufox
make dev         # uvicorn con reload en :8087, docs en /docs
make test        # pytest (sin red: provider falso)
make lint        # ruff
```

## Uso
```bash
# Todos los comentarios + respuestas (JSON)
curl "http://localhost:8087/v1/comments?url=https://www.tiktok.com/@usuario/video/1234567890123456789"

# CSV, solo 100, sin respuestas
curl "http://localhost:8087/v1/comments?url=<URL>&max_comments=100&include_replies=false&format=csv" -o comentarios.csv

# Videos con miles de comentarios: job en segundo plano
curl -X POST http://localhost:8087/v1/comments -H 'Content-Type: application/json' \
  -d '{"url":"https://vm.tiktok.com/XXXXXXX/","async":true}'
curl http://localhost:8087/v1/jobs/<job_id>                       # estado + progreso
curl "http://localhost:8087/v1/jobs/<job_id>/result?format=csv" -o comentarios.csv
```

Acepta URL larga, link corto `vm.tiktok.com`/`vt.tiktok.com` o el ID numérico.
Documentación interactiva en `/docs` (OpenAPI).
Interfaz web para lanzar jobs y descargar resultados en [`/app`](https://tiktok.xmls.app/app).

### Despliegue público
La instancia en `abc` está disponible en [tiktok.xmls.app](https://tiktok.xmls.app/docs)
mediante Cloudflare Tunnel. Se probaron el enlace corto
`https://vt.tiktok.com/ZSGjRsTrd/` y el enlace largo del mismo video con la
extracción JSON y CSV. El CSV de esa prueba se puede descargar desde
[`/exports/7717447722831187220.csv`](https://tiktok.xmls.app/exports/7717447722831187220.csv).
Para publicar otro CSV, guárdalo como `exports/<video_id>.csv` en el servidor;
la ruta `GET /exports/<video_id>.csv` lo sirve directamente. La carpeta
`exports/` queda fuera de Git y de la imagen Docker.

Las extracciones tienen un límite inicial de 6 solicitudes por IP y 30 en
total por minuto; al superarlo la API responde `429` con `Retry-After`.
En `abc`, el túnel es la única entrada al puerto de la API y
`TRUST_CF_CONNECTING_IP=true` permite distinguir las IP de los clientes.
Los jobs se guardan en `data/jobs.sqlite3` para conservar los resultados
después de un reinicio. Los jobs interrumpidos se marcan como error.
Como máximo quedan 10 jobs activos o esperando a la vez.

### Parámetros
| Parámetro | Default | Qué hace |
|---|---|---|
| `url` / `video_id` | — | Video a extraer (obligatorio) |
| `max_comments` | `0` | `0` = todos los principales que TikTok entregue |
| `include_replies` | `true` | Trae también las respuestas de cada comentario |
| `max_replies_per_comment` | `0` | `0` = todas las respuestas |
| `backend` | `auto` | `auto` \| `browser` \| `tikwm` \| `tiktokapi` \| `apify` |
| `format` | `json` | `json` \| `csv` |
| `async` | `false` | Devuelve `job_id` y trabaja en segundo plano |
| `include_raw` | `false` | Incluye el JSON crudo de TikTok en cada comentario |

### Respuesta
```json
{
  "video_id": "6718335390845095173",
  "backend": "tikwm",
  "total_reported_by_tiktok": 2490,
  "count": 2513, "top_level_count": 1556, "reply_count": 957,
  "complete": true, "took_seconds": 42.1, "warnings": [],
  "comments": [{
    "id": "…", "parent_id": null, "is_reply": false,
    "text": "…", "created_at": "2026-…", "like_count": 123, "reply_count": 4,
    "author": {"username": "…", "nickname": "…", "profile_url": "https://www.tiktok.com/@…"}
  }]
}
```
`total_reported_by_tiktok` es el contador que devuelve el proveedor; puede
incluir respuestas y diferir de los registros accesibles. `complete=false`
indica que la paginación o las respuestas quedaron parciales.

## Configuración (entorno)
| Variable | Default | Para qué |
|---|---|---|
| `PORT` / `HOST` | `8087` / `0.0.0.0` | Escucha del servidor |
| `BIND_IP` | `127.0.0.1` | IP del host en docker compose; cambia a tu IP de Tailscale si necesitas acceso por tailnet |
| `API_KEY` | — | Si se define, exige header `X-API-Key`. **Ponla si expones la API.** |
| `MS_TOKEN` | — | Cookie `msToken` de tiktok.com; reduce bloqueos, rota cada tanto |
| `APIFY_TOKEN` | — | Activa el respaldo pago |
| `TIKTOK_PROXY` | — | `http://user:pass@host:puerto` si tu IP está bloqueada |
| `MAX_COMMENTS_CAP` | `50000` | Tope duro por extracción |
| `MAX_CONCURRENT_EXTRACTIONS` | `2` | Navegadores simultáneos (freno de RAM/ritmo) |
| `EXTRACTION_TIMEOUT_SECONDS` | `1800` | Timeout total por extracción |
| `RATE_LIMIT_PER_MINUTE` | `6` | Extracciones por IP durante 60 segundos |
| `RATE_LIMIT_GLOBAL_PER_MINUTE` | `30` | Extracciones totales por proceso durante 60 segundos |
| `TRUST_CF_CONNECTING_IP` | `false` | Usa la IP enviada por Cloudflare; actívalo solo si el túnel es la única entrada |
| `JOB_DB_PATH` | — | SQLite para jobs; Docker usa `/app/data/jobs.sqlite3` |
| `MAX_PENDING_JOBS` | `10` | Tope de jobs activos o en espera |

## Si TikTok te bloquea
Error típico: *"respuesta vacía (bloqueo anti-bot)"*. En orden:
1. Corre la API desde tu red de casa, no desde un VPS/datacenter.
2. Define `MS_TOKEN` con una cookie fresca.
3. Baja el ritmo: menos videos seguidos, `MAX_CONCURRENT_EXTRACTIONS=1`.
4. Activa `APIFY_TOKEN` como respaldo (centavos por video típico).

## Estructura
```
src/tiktok_comments_api/
  api/        rutas, esquemas HTTP, auth, factory de la app
  services/   orquestación (fallback, límites) y jobs
  providers/  browser, tikwm, tiktokapi y apify, tras un Protocol
  domain/     modelos y errores, sin dependencias externas
  utils/      resolución de URLs (anti-SSRF), export CSV
tests/        unitarios + API con provider falso
docs/         arquitectura y ruta de escalado
```
