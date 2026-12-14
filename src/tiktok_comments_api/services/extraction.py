"""Orquestador de extracciones: elige provider, aplica fallback y límites.

Es la única pieza que conoce el orden de providers. La API HTTP y los jobs
hablan con este servicio, nunca con un provider directo.
"""
from __future__ import annotations

import asyncio
import logging
import time

from ..config import Settings
from ..domain.errors import ExtractionFailed, ProviderUnavailable
from ..domain.models import Backend, ExtractionRequest, ExtractionResult
from ..providers.apify_provider import ApifyProvider
from ..providers.base import CommentProvider, ProgressCallback, ProviderResult
from ..providers.browser_provider import BrowserProvider
from ..providers.tiktokapi_provider import TikTokApiProvider
from ..providers.tikwm_provider import TikwmProvider
from ..utils.urls import resolve_video_ref

logger = logging.getLogger(__name__)


def build_providers(settings: Settings) -> dict[str, CommentProvider]:
    """Registro de providers disponibles según la configuración."""
    providers: dict[str, CommentProvider] = {
        BrowserProvider.name: BrowserProvider(settings),
        TikwmProvider.name: TikwmProvider(settings),
        TikTokApiProvider.name: TikTokApiProvider(settings),
    }
    if settings.apify_token:
        providers[ApifyProvider.name] = ApifyProvider(settings)
    return providers


class ExtractionService:
    def __init__(self, settings: Settings,
                 providers: dict[str, CommentProvider] | None = None):
        self._settings = settings
        self._providers = providers if providers is not None else build_providers(settings)
        # Freno de concurrencia: cada extracción gratis levanta un Chromium.
        # Al escalar a varias réplicas, este semáforo se mueve a la cola de jobs.
        self._semaphore = asyncio.Semaphore(settings.max_concurrent_extractions)

    @property
    def available_backends(self) -> list[str]:
        return sorted(self._providers)

    def _provider_order(self, backend: Backend) -> list[str]:
        if backend is Backend.AUTO:
            order = [name for name in ("browser", "tikwm", "tiktokapi", "apify")
                     if name in self._providers]
        else:
            order = [backend.value] if backend.value in self._providers else []
        return order

    async def extract(self, request: ExtractionRequest,
                      *, progress: ProgressCallback = lambda n, t: None) -> ExtractionResult:
        video = await resolve_video_ref(request.video)
        order = self._provider_order(request.backend)
        if not order:
            raise ExtractionFailed({
                request.backend.value: "provider no disponible "
                                       "(revisa la configuración, p. ej. APIFY_TOKEN)"
            })

        started = time.monotonic()
        failures: dict[str, str] = {}
        combined: ProviderResult | None = None
        used: list[str] = []
        async with self._semaphore:
            for name in order:
                provider = self._providers[name]
                try:
                    logger.info("extrayendo video=%s backend=%s", video.video_id, name)
                    result = await asyncio.wait_for(
                        provider.fetch(video, request, progress=progress),
                        timeout=self._settings.extraction_timeout_seconds,
                    )
                except (ProviderUnavailable, TimeoutError) as exc:
                    timeout = self._settings.extraction_timeout_seconds
                    failures[name] = str(exc) or f"timeout tras {timeout}s"
                    logger.warning("backend %s falló para %s: %s", name, video.video_id, exc)
                    continue

                if combined is None:
                    combined = result
                    used.append(name)
                else:
                    seen = {comment.id for comment in combined.comments}
                    additions = [comment for comment in result.comments if comment.id not in seen]
                    if additions:
                        combined.comments.extend(additions)
                        used.append(name)
                    combined.complete = combined.complete or result.complete
                    combined.total_reported_by_tiktok = (
                        result.total_reported_by_tiktok
                        or combined.total_reported_by_tiktok
                    )
                if request.backend is not Backend.AUTO or result.complete:
                    break
                failures[name] = "extracción parcial; se probó el siguiente proveedor"
        if combined is not None:
            result = combined
            name = "+".join(used)
            top_level = sum(1 for c in result.comments if not c.is_reply)
            warnings = [f"{n}: {m}" for n, m in failures.items() if n not in used]
            if (result.total_reported_by_tiktok is not None
                    and len(result.comments) < result.total_reported_by_tiktok
                    and not request.max_comments):
                warnings.append(
                    f"Se obtuvieron {len(result.comments)} de "
                    f"{result.total_reported_by_tiktok} comentarios reportados"
                )
            return ExtractionResult(
                video_id=video.video_id,
                url=video.url,
                backend=name,
                total_reported_by_tiktok=result.total_reported_by_tiktok,
                complete=result.complete and (
                    not request.max_comments or top_level < request.max_comments
                ),
                took_seconds=round(time.monotonic() - started, 1),
                warnings=warnings,
                comments=result.comments,
            )
        raise ExtractionFailed(failures)
