"""Provider de respaldo: actor de Apify (pago por comentario).

Solo existe si hay APIFY_TOKEN. Útil cuando TikTok bloquea la IP propia:
Apify pone la infraestructura de scraping y cobra centavos por video típico.
"""
from __future__ import annotations

import logging

import httpx

from ..config import Settings
from ..domain.errors import ProviderUnavailable
from ..domain.models import ExtractionRequest
from ..utils.urls import VideoRef
from .base import ProgressCallback, ProviderResult
from .normalizers import from_apify_row

logger = logging.getLogger(__name__)


class ApifyProvider:
    name = "apify"

    def __init__(self, settings: Settings, *, client: httpx.AsyncClient | None = None):
        self._settings = settings
        self._client = client

    async def fetch(self, video: VideoRef, request: ExtractionRequest,
                    *, progress: ProgressCallback) -> ProviderResult:
        if not self._settings.apify_token:
            raise ProviderUnavailable("Falta APIFY_TOKEN para el provider apify")

        per_post = min(request.max_comments or self._settings.max_comments_cap,
                       self._settings.max_comments_cap)
        payload = {
            "postURLs": [video.url],
            "commentsPerPost": per_post,
            "topLevelCommentsPerPost": per_post,
            "maxRepliesPerComment": (
                (request.max_replies_per_comment or per_post)
                if request.include_replies else 0
            ),
        }
        endpoint = (
            f"https://api.apify.com/v2/acts/{self._settings.apify_actor}"
            "/run-sync-get-dataset-items"
        )
        owns_client = self._client is None
        client = self._client or httpx.AsyncClient(timeout=900)
        try:
            response = await client.post(
                endpoint,
                params={"token": self._settings.apify_token},
                json=payload,
            )
            response.raise_for_status()
            rows = response.json()
        except httpx.HTTPError as exc:
            raise ProviderUnavailable(f"Apify respondió mal: {exc}") from exc
        finally:
            if owns_client:
                await client.aclose()

        comments, seen = [], set()
        for row in rows if isinstance(rows, list) else []:
            comment = from_apify_row(row, include_raw=request.include_raw)
            if comment.id and comment.id not in seen:
                seen.add(comment.id)
                comments.append(comment)
        progress(len(comments), None)
        return ProviderResult(comments=comments, total_reported_by_tiktok=None)
