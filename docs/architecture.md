# Arquitectura

## Capas

```
HTTP (api/)            rutas delgadas, esquemas, auth, errores -> códigos HTTP
   │
Servicios (services/)  orquestación: orden de providers, fallback, límites, jobs
   │
Providers (providers/) un provider = una forma de obtener comentarios de un video
   │
Dominio (domain/)      modelos y errores; no depende de nada externo
```

La dependencia siempre apunta hacia adentro: el dominio no conoce FastAPI ni
TikTok; los providers no conocen HTTP; las rutas no conocen providers.
`create_app(settings, providers=...)` permite inyectar un provider falso en
tests, así la suite corre sin red ni navegador.

## Providers

| Provider | Costo | Cómo funciona | Cuándo falla |
|---|---|---|---|
| `browser` | gratis | Camoufox carga TikTok y captura las solicitudes firmadas que hace la página al desplazar comentarios y abrir respuestas | la interfaz puede no exponer todos los registros; `complete=false` |
| `tikwm` | gratis | API pública de TikWM con paginación de comentarios y respuestas | límites o cambios del servicio externo |
| `tiktokapi` | gratis | Chromium headless + librería TikTokApi, pagina el endpoint interno de comentarios y respuestas | IP de datacenter / ritmo alto -> respuesta vacía (anti-bot) |
| `apify` | pago | Actor `clockworks/tiktok-comments-scraper` vía API | sin `APIFY_TOKEN`, saldo agotado |

Con `backend=auto` se intenta en ese orden. Un resultado parcial permite probar
el siguiente proveedor; se unen los registros por ID, conservando primero los
datos obtenidos directamente de TikTok. El resultado
incluye `warnings` con el motivo si hubo fallback. Agregar un provider nuevo es implementar el
`Protocol` de `providers/base.py` y registrarlo en `build_providers`.

No hay API oficial para esto: la Research API de TikTok es solo para
investigadores aprobados y la Display/Business API solo cubre cuentas que
autorizaron la app.

## Escalado

Estado actual: una instancia, jobs persistidos en SQLite, semáforo de concurrencia
(`MAX_CONCURRENT_EXTRACTIONS`, el proveedor `browser` levanta Camoufox).

Ruta de crecimiento, en orden:

1. **Más concurrencia en un host:** subir el semáforo vigilando RAM
   (~300-500 MB por Chromium). El compose ya limita el contenedor a 2 GB/2 CPU.
2. **Cola de jobs real:** implementar `JobStore` sobre Redis y mover la
   ejecución a workers (arq/Celery). La interfaz ya está separada en
   `services/jobs.py`; la API HTTP no cambia.
3. **Varias réplicas de API:** con jobs en Redis, la API queda stateless y se
   puede balancear. Los workers con navegador escalan aparte, idealmente en
   IPs residenciales distintas para repartir el riesgo de bloqueo.
4. **Caché de resultados:** guardar extracciones por `video_id` con TTL en
   Redis/Postgres; la mayoría de pedidos repetidos no necesita re-extraer.

## Seguridad

- `API_KEY` opcional con comparación en tiempo constante; actívala si la API
  sale de tu red/tailnet.
- Solo se siguen redirecciones hacia `*.tiktok.com` (anti-SSRF).
- Secretos solo por entorno; CI corre gitleaks sobre el historial y
  pre-commit lo corre local.
- El contenedor corre como usuario sin privilegios y con límites de recursos.
- Los usernames de comentaristas son datos personales: guarda solo lo que
  necesitas y no publiques listas de comentaristas.
