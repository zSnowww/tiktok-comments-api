"""Contrato de un provider de comentarios.

Un provider sabe obtener comentarios de UN video y nada más: no conoce HTTP,
ni jobs, ni CSV. Agregar un provider nuevo = implementar este Protocol y
registrarlo en `services.extraction.build_providers`.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from ..domain.models import Comment, ExtractionRequest
from ..utils.urls import VideoRef

# (extraídos hasta ahora, total que reporta TikTok si se conoce)
ProgressCallback = Callable[[int, int | None], None]


@dataclass(slots=True)
class ProviderResult:
    comments: list[Comment]
    total_reported_by_tiktok: int | None = None
    complete: bool = True


class CommentProvider(Protocol):
    name: str

    async def fetch(
        self,
        video: VideoRef,
        request: ExtractionRequest,
        *,
        progress: ProgressCallback,
    ) -> ProviderResult:
        """Devuelve los comentarios o levanta ProviderUnavailable."""
        ...
