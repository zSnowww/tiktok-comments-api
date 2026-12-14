"""Rutas HTTP. Delgadas a propósito: validan, delegan al servicio, serializan."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse

from .. import __version__
from ..config import Settings
from ..domain.errors import JobNotFound
from ..domain.models import Backend, ExtractionRequest, JobStatus
from ..services.extraction import ExtractionService
from ..services.jobs import JobService
from ..utils.csv_export import result_to_csv
from .deps import get_extraction, get_jobs, get_settings, require_api_key
from .schemas import ExtractIn, OutputFormat, job_out, result_out
from .web import dashboard

router = APIRouter()


@router.get("/app", response_class=HTMLResponse, tags=["web"])
async def web_app() -> HTMLResponse:
    return dashboard()


@router.get("/", tags=["meta"])
async def index() -> dict:
    return {
        "name": "tiktok-comments-api",
        "version": __version__,
        "docs": "/docs",
        "endpoints": {
            "GET /v1/comments?url=<url>&max_comments=0&include_replies=true&format=json|csv":
                "max_comments=0 trae todos",
            "POST /v1/comments": "mismo contrato en JSON; async=true devuelve job_id",
            "GET /v1/jobs/{id}": "estado y progreso de un job",
            "GET /v1/jobs/{id}/result?format=json|csv": "resultado de un job",
            "GET /health": "liveness + providers disponibles",
        },
    }


@router.get("/health", tags=["meta"])
async def health(
    settings: Annotated[Settings, Depends(get_settings)],
    extraction: Annotated[ExtractionService, Depends(get_extraction)],
) -> dict:
    return {
        "ok": True,
        "version": __version__,
        "backends": extraction.available_backends,
        "ms_token_configured": bool(settings.ms_token),
        "auth_required": bool(settings.api_key),
    }


async def _extract_response(
    request: ExtractionRequest,
    *,
    fmt: OutputFormat,
    run_async: bool,
    extraction: ExtractionService,
    jobs: JobService,
) -> Response:
    if run_async:
        job = jobs.start(request)
        return JSONResponse(
            status_code=202,
            content={"job_id": job.id, "status_url": f"/v1/jobs/{job.id}"},
        )
    result = await extraction.extract(request)
    if fmt is OutputFormat.CSV:
        return PlainTextResponse(result_to_csv(result), media_type="text/csv")
    return JSONResponse(content=result_out(result))


@router.get("/v1/comments", tags=["comments"], dependencies=[Depends(require_api_key)])
async def get_comments(
    extraction: Annotated[ExtractionService, Depends(get_extraction)],
    jobs: Annotated[JobService, Depends(get_jobs)],
    url: Annotated[str | None, Query(description="URL larga o corta del video")] = None,
    video_id: Annotated[str | None, Query(description="ID numérico del video")] = None,
    max_comments: Annotated[int, Query(ge=0, description="0 = todos")] = 0,
    include_replies: bool = True,
    max_replies_per_comment: Annotated[int, Query(ge=0)] = 0,
    backend: Backend = Backend.AUTO,
    format: OutputFormat = OutputFormat.JSON,
    include_raw: bool = False,
    async_: Annotated[bool, Query(alias="async")] = False,
) -> Response:
    payload = ExtractIn(
        url=url, video_id=video_id, max_comments=max_comments,
        include_replies=include_replies,
        max_replies_per_comment=max_replies_per_comment,
        backend=backend, format=format, include_raw=include_raw,
    )
    return await _extract_response(
        payload.to_request(), fmt=format, run_async=async_,
        extraction=extraction, jobs=jobs,
    )


@router.post("/v1/comments", tags=["comments"], dependencies=[Depends(require_api_key)])
async def post_comments(
    payload: ExtractIn,
    extraction: Annotated[ExtractionService, Depends(get_extraction)],
    jobs: Annotated[JobService, Depends(get_jobs)],
) -> Response:
    return await _extract_response(
        payload.to_request(), fmt=payload.format, run_async=payload.async_,
        extraction=extraction, jobs=jobs,
    )


@router.get("/v1/jobs/{job_id}", tags=["jobs"], dependencies=[Depends(require_api_key)])
async def get_job(
    job_id: str,
    jobs: Annotated[JobService, Depends(get_jobs)],
) -> dict:
    return job_out(jobs.get(job_id))


@router.get("/v1/jobs/{job_id}/result", tags=["jobs"],
            dependencies=[Depends(require_api_key)])
async def get_job_result(
    job_id: str,
    jobs: Annotated[JobService, Depends(get_jobs)],
    format: OutputFormat = OutputFormat.JSON,
) -> Response:
    job = jobs.get(job_id)
    if job.status is not JobStatus.DONE or job.result is None:
        return JSONResponse(
            status_code=409,
            content={"status": job.status.value, "error": job.error},
        )
    if format is OutputFormat.CSV:
        return PlainTextResponse(result_to_csv(job.result), media_type="text/csv")
    return JSONResponse(content=result_out(job.result))


# Re-exportado para que app.py registre el handler sin importar dominio directo.
__all__ = ["router", "JobNotFound"]
