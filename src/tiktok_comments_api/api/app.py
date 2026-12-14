"""Factory de la aplicación FastAPI.

`create_app` recibe settings y providers inyectables: los tests levantan la
app con un provider falso, sin red ni navegador.
"""
from __future__ import annotations

import logging
import os
import re
import time
import uuid
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse

from .. import __version__
from ..config import Settings
from ..domain.errors import (
    ExtractionFailed,
    InvalidVideoReference,
    JobCapacityExceeded,
    JobNotFound,
)
from ..providers.base import CommentProvider
from ..services.extraction import ExtractionService
from ..services.jobs import JobService, SQLiteJobStore
from .rate_limit import ExtractionRateLimiter
from .routes import router

logger = logging.getLogger(__name__)


def create_app(
    settings: Settings | None = None,
    *,
    providers: dict[str, CommentProvider] | None = None,
) -> FastAPI:
    settings = settings or Settings.from_env()
    logging.basicConfig(
        level=settings.log_level,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )

    app = FastAPI(
        title="TikTok Comments API",
        version=__version__,
        description="Extrae comentarios y respuestas de videos públicos de TikTok "
                    "en JSON o CSV. La respuesta indica si la extracción quedó parcial.",
    )
    extraction = ExtractionService(settings, providers=providers)
    app.state.settings = settings
    app.state.extraction = extraction
    store = SQLiteJobStore(settings.job_db_path) if settings.job_db_path else None
    app.state.jobs = JobService(
        extraction, store=store, max_pending_jobs=settings.max_pending_jobs
    )
    limiter = ExtractionRateLimiter(
        settings.rate_limit_per_minute,
        settings.rate_limit_global_per_minute,
        trust_cf_ip=settings.trust_cf_connecting_ip,
    )

    @app.get("/exports/{video_id}.csv", tags=["exports"])
    async def download_export(video_id: str) -> FileResponse:
        if not re.fullmatch(r"\d{6,}", video_id):
            raise HTTPException(status_code=404)
        filename = f"tiktok-comments-{video_id}.csv"
        path = Path(os.getenv("EXPORTS_DIR", "/app/exports")) / filename
        if not path.is_file():
            raise HTTPException(status_code=404)
        return FileResponse(path, media_type="text/csv; charset=utf-8", filename=filename)

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
        started = time.monotonic()
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        logger.info(
            "%s %s -> %s (%.0f ms) [%s]",
            request.method, request.url.path, response.status_code,
            (time.monotonic() - started) * 1000, request_id,
        )
        return response

    @app.middleware("http")
    async def limit_extractions(request: Request, call_next):
        if request.url.path == "/v1/comments" and request.method in {"GET", "POST"}:
            retry_after = await limiter.allow(request)
            if retry_after:
                return JSONResponse(
                    status_code=429,
                    content={"error": "Demasiadas extracciones; vuelve a intentar luego"},
                    headers={"Retry-After": str(retry_after)},
                )
        return await call_next(request)

    @app.exception_handler(InvalidVideoReference)
    async def _invalid_video(_: Request, exc: InvalidVideoReference) -> JSONResponse:
        return JSONResponse(status_code=400, content={"error": str(exc)})

    @app.exception_handler(ValueError)
    async def _value_error(_: Request, exc: ValueError) -> JSONResponse:
        return JSONResponse(status_code=400, content={"error": str(exc)})

    @app.exception_handler(JobNotFound)
    async def _job_not_found(_: Request, exc: JobNotFound) -> JSONResponse:
        return JSONResponse(status_code=404, content={"error": str(exc)})

    @app.exception_handler(JobCapacityExceeded)
    async def _job_capacity(_: Request, exc: JobCapacityExceeded) -> JSONResponse:
        return JSONResponse(
            status_code=429, content={"error": str(exc)}, headers={"Retry-After": "10"}
        )

    @app.exception_handler(ExtractionFailed)
    async def _extraction_failed(_: Request, exc: ExtractionFailed) -> JSONResponse:
        return JSONResponse(
            status_code=502,
            content={"error": str(exc), "failures": exc.failures},
        )

    app.include_router(router)
    return app
