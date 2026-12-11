"""Dependencias de FastAPI: acceso a servicios y autenticación por API key."""
from __future__ import annotations

import secrets
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request

from ..config import Settings
from ..services.extraction import ExtractionService
from ..services.jobs import JobService


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_extraction(request: Request) -> ExtractionService:
    return request.app.state.extraction


def get_jobs(request: Request) -> JobService:
    return request.app.state.jobs


async def require_api_key(
    settings: Annotated[Settings, Depends(get_settings)],
    x_api_key: Annotated[str | None, Header()] = None,
) -> None:
    """Si API_KEY está definida, exige el header X-API-Key (comparación segura)."""
    if settings.api_key and not secrets.compare_digest(x_api_key or "", settings.api_key):
        raise HTTPException(status_code=401, detail="X-API-Key inválida o ausente")
