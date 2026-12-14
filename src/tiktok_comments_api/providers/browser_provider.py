"""Extrae comentarios de las solicitudes que hace la página oficial de TikTok.

Camoufox ejecuta el sitio real; TikTok firma y pagina sus propias solicitudes.
No reutilizamos firmas ni llamamos a un intermediario para obtener los datos.
"""
from __future__ import annotations

import asyncio
import logging
import re
from urllib.parse import parse_qs, urlparse

from ..config import Settings
from ..domain.errors import ProviderUnavailable
from ..domain.models import Comment, ExtractionRequest
from ..utils.urls import VideoRef
from .base import ProgressCallback, ProviderResult
from .normalizers import from_tiktok_raw

logger = logging.getLogger(__name__)
_REPLIES = re.compile(r"^View\s+\d+\s+repl", re.I)


class _Collector:
    def __init__(self, video_id: str, request: ExtractionRequest, progress: ProgressCallback):
        self.video_id = video_id
        self.request = request
        self.progress = progress
        self.comments: dict[str, Comment] = {}
        self.total: int | None = None
        self.top_has_more = True
        self.top_pages = 0
        self.reply_pages: dict[str, int] = {}
        self.pending: set[asyncio.Task] = set()

    def listen(self, response) -> None:
        path = urlparse(response.url).path
        if path not in ("/api/comment/list/", "/api/comment/list/reply/"):
            return
        task = asyncio.create_task(self._consume(response, path))
        self.pending.add(task)
        task.add_done_callback(self.pending.discard)

    async def _consume(self, response, path: str) -> None:
        try:
            data = await response.json()
        except Exception:  # TikTok sometimes returns an empty 200 body.
            return
        if not isinstance(data, dict) or data.get("status_code") != 0:
            return
        query = parse_qs(urlparse(response.url).query)
        parent = query.get("comment_id", [None])[0] if path.endswith("/reply/") else None
        if parent is None and query.get("aweme_id", [None])[0] != self.video_id:
            return
        if parent and not self.request.include_replies:
            return
        raw_comments = data.get("comments") or []
        if parent:
            self.reply_pages[parent] = self.reply_pages.get(parent, 0) + 1
        else:
            self.top_pages += 1
            self.top_has_more = bool(data.get("has_more"))
            if isinstance(data.get("total"), int):
                self.total = data["total"]
        for raw in raw_comments:
            cid = str(raw.get("cid") or "")
            if cid and cid not in self.comments:
                self.comments[cid] = from_tiktok_raw(
                    raw, parent_id=parent, include_raw=self.request.include_raw
                )
        self.progress(len(self.comments), self.total)

    async def drain(self) -> None:
        if self.pending:
            await asyncio.gather(*list(self.pending), return_exceptions=True)

    @property
    def top_count(self) -> int:
        return sum(not c.is_reply for c in self.comments.values())


class BrowserProvider:
    name = "browser"

    def __init__(self, settings: Settings):
        self._settings = settings

    async def fetch(self, video: VideoRef, request: ExtractionRequest,
                    *, progress: ProgressCallback) -> ProviderResult:
        try:
            from camoufox.async_api import AsyncCamoufox
        except ImportError as exc:
            raise ProviderUnavailable(f"Camoufox no está instalado: {exc}") from exc

        collector = _Collector(video.video_id, request, progress)
        try:
            proxy = {"server": self._settings.tiktok_proxy} if self._settings.tiktok_proxy else None
            async with AsyncCamoufox(headless=True, addons=[], proxy=proxy) as browser:
                page = await browser.new_page()
                page.on("response", collector.listen)
                for attempt in range(3):
                    await page.goto(video.url, wait_until="domcontentloaded", timeout=45000)
                    try:
                        await page.locator('[data-e2e="comment-icon"]').first.click(
                            timeout=20000
                        )
                    except Exception:
                        logger.debug("TikTok no mostró botón de comentarios; intento %s", attempt)
                        continue
                    for _ in range(20):
                        await page.wait_for_timeout(500)
                        await collector.drain()
                        if collector.top_pages and collector.top_count:
                            break
                    if collector.top_count:
                        break
                if not collector.top_pages or not collector.top_count:
                    raise ProviderUnavailable("TikTok no entregó comentarios al navegador")

                cap = min(request.max_comments or self._settings.max_comments_cap,
                          self._settings.max_comments_cap)
                stalled = 0
                while collector.top_has_more and collector.top_count < cap and stalled < 6:
                    before = collector.top_count
                    items = page.locator('[data-e2e="comment-level-1"]')
                    if await items.count() == 0:
                        break
                    last = items.last
                    await last.scroll_into_view_if_needed(timeout=10000)
                    await last.hover(timeout=10000)
                    await page.mouse.wheel(0, 1500)
                    await page.wait_for_timeout(2500)
                    await collector.drain()
                    stalled = stalled + 1 if collector.top_count == before else 0

                top_complete = not collector.top_has_more or collector.top_count >= cap
                if request.include_replies:
                    await self._fetch_replies(page, collector, request)
                await collector.drain()
                top = [c for c in collector.comments.values() if not c.is_reply][:cap]
                parent_ids = {c.id for c in top}
                replies = [c for c in collector.comments.values()
                           if c.is_reply and c.parent_id in parent_ids]
                if request.max_replies_per_comment:
                    counts: dict[str, int] = {}
                    limited = []
                    for reply in replies:
                        parent_id = reply.parent_id or ""
                        n = counts.get(parent_id, 0)
                        if n < request.max_replies_per_comment:
                            limited.append(reply)
                            counts[parent_id] = n + 1
                    replies = limited
                replies_complete = not request.include_replies or all(
                    sum(c.parent_id == parent.id for c in replies) >= parent.reply_count
                    for parent in top if parent.reply_count
                )
                return ProviderResult(
                    comments=top + replies,
                    total_reported_by_tiktok=collector.total,
                    complete=top_complete and replies_complete,
                )
        except ProviderUnavailable:
            raise
        except Exception as exc:
            raise ProviderUnavailable(f"Navegador TikTok: {type(exc).__name__}: {exc}") from exc

    async def _fetch_replies(self, page, collector: _Collector,
                             request: ExtractionRequest) -> None:
        del request
        # Each click replaces "View N replies" with "Hide replies". The
        # response URL contains the parent ID, so DOM order is irrelevant.
        buttons = page.get_by_text(_REPLIES)
        attempts = 0
        index = 0
        while index < await buttons.count() and attempts < 500:
            attempts += 1
            before = await buttons.count()
            button = buttons.nth(index)
            try:
                await button.scroll_into_view_if_needed(timeout=5000)
                await button.click(timeout=5000)
                await page.wait_for_timeout(650)
                await collector.drain()
            except Exception:
                logger.debug("No se pudo abrir un bloque de respuestas")
                index += 1
                continue
            if await buttons.count() >= before:
                index += 1
