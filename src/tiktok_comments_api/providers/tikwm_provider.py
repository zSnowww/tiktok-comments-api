"""Public TikWM comment endpoints, used when TikTok's own web API blocks us."""
from __future__ import annotations

import asyncio
import time

import httpx

from ..config import Settings
from ..domain.errors import ProviderUnavailable
from ..domain.models import Comment, ExtractionRequest
from ..utils.urls import VideoRef
from .base import ProgressCallback, ProviderResult
from .normalizers import from_tikwm_raw

_BASE_URL = "https://www.tikwm.com/api/comment/"
_PAGE_SIZE = 50
_MIN_REQUEST_INTERVAL = 1.25


class TikwmProvider:
    name = "tikwm"

    def __init__(self, settings: Settings):
        self._settings = settings
        self._request_lock = asyncio.Lock()
        self._last_request = 0.0

    async def _get(self, client: httpx.AsyncClient, path: str, params: dict) -> dict:
        for attempt in range(4):
            retry_delay = 0.0
            async with self._request_lock:
                delay = _MIN_REQUEST_INTERVAL - (time.monotonic() - self._last_request)
                if delay > 0:
                    await asyncio.sleep(delay)
                try:
                    response = await client.get(path, params=params)
                    response.raise_for_status()
                    payload = response.json()
                except httpx.HTTPStatusError as exc:
                    if exc.response.status_code not in {429, 502, 503, 504} or attempt == 3:
                        raise ProviderUnavailable(f"TikWM no respondió: {exc}") from exc
                    retry_after = exc.response.headers.get("Retry-After", "")
                    retry_delay = (max(1.0, min(float(retry_after), 30))
                                   if retry_after.isdecimal() else 1.5 * (attempt + 1))
                    payload = None
                except (httpx.HTTPError, ValueError) as exc:
                    raise ProviderUnavailable(f"TikWM no respondió: {exc}") from exc
                finally:
                    self._last_request = time.monotonic()
            if retry_delay:
                await asyncio.sleep(retry_delay)
                continue
            assert payload is not None
            if payload.get("code") == 0 and isinstance(payload.get("data"), dict):
                return payload["data"]
            message = str(payload.get("msg") or "respuesta inválida")
            if "limit" in message.lower() and attempt < 3:
                await asyncio.sleep(1.5 * (attempt + 1))
                continue
            raise ProviderUnavailable(f"TikWM rechazó la solicitud: {message}")
        raise ProviderUnavailable("TikWM agotó los reintentos")

    async def _pages(
        self, client: httpx.AsyncClient, path: str, params: dict,
        *, parent_id: str | None, limit: int, include_raw: bool,
        seen: set[str], comments: list[Comment], progress: ProgressCallback,
        reported: int | None,
    ) -> tuple[int | None, bool]:
        cursor = 0
        empty_pages = 0
        added = 0
        complete = False
        while added < limit:
            data = await self._get(
                client, path,
                {**params, "count": min(_PAGE_SIZE, limit - added), "cursor": cursor},
            )
            if parent_id is None:
                reported = data.get("total", reported)
            new = 0
            for raw in data.get("comments") or []:
                comment = from_tikwm_raw(raw, parent_id=parent_id, include_raw=include_raw)
                if comment.id and comment.id not in seen:
                    seen.add(comment.id)
                    comments.append(comment)
                    added += 1
                    new += 1
                    if added >= limit:
                        break
            progress(len(comments), reported)
            if not data.get("hasMore"):
                complete = True
                break
            next_cursor = data.get("cursor")
            if next_cursor is None or next_cursor == cursor:
                break
            empty_pages = empty_pages + 1 if new == 0 else 0
            if empty_pages >= 2:
                break
            cursor = next_cursor
        return reported, complete

    async def fetch(
        self, video: VideoRef, request: ExtractionRequest,
        *, progress: ProgressCallback,
    ) -> ProviderResult:
        comments: list[Comment] = []
        seen: set[str] = set()
        limit = min(request.max_comments or self._settings.max_comments_cap,
                    self._settings.max_comments_cap)
        async with httpx.AsyncClient(base_url=_BASE_URL, timeout=30) as client:
            reported, complete = await self._pages(
                client, "list", {"url": video.video_id},
                parent_id=None, limit=limit, include_raw=request.include_raw,
                seen=seen, comments=comments, progress=progress, reported=None,
            )
            if request.include_replies:
                parents = [c for c in comments if c.reply_count > 0]
                for parent in parents:
                    _, replies_complete = await self._pages(
                        client, "reply",
                        {"video_id": video.video_id, "comment_id": parent.id},
                        parent_id=parent.id,
                        limit=request.max_replies_per_comment or self._settings.max_comments_cap,
                        include_raw=request.include_raw, seen=seen, comments=comments,
                        progress=progress, reported=reported,
                    )
                    complete = complete and replies_complete
        if not comments and reported:
            raise ProviderUnavailable("TikWM no entregó comentarios aunque reporta que existen")
        return ProviderResult(
            comments=comments, total_reported_by_tiktok=reported, complete=complete
        )
