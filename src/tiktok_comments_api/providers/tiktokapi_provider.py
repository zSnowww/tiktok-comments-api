"""Provider gratis: Chromium headless (Playwright) + librería TikTokApi.

Pagina el endpoint interno de comentarios y el de respuestas hasta agotar.
Funciona mejor desde IP residencial que desde un datacenter; si TikTok
responde vacío es bloqueo anti-bot y se levanta ProviderUnavailable para
que el orquestador pruebe el siguiente provider.
"""
from __future__ import annotations

import asyncio
import logging
import urllib.parse

from ..config import Settings
from ..domain.errors import ProviderUnavailable
from ..domain.models import Comment, ExtractionRequest
from ..utils.urls import VideoRef
from .base import ProgressCallback, ProviderResult
from .normalizers import from_tiktok_raw

logger = logging.getLogger(__name__)

_PAGE_SIZE = 20
_PAGE_DELAY_SECONDS = 0.4  # ritmo prudente: menos bloqueos


class TikTokApiProvider:
    name = "tiktokapi"

    def __init__(self, settings: Settings):
        self._settings = settings

    def _session_kwargs(self) -> dict:
        kwargs: dict = {}
        if self._settings.tiktok_proxy:
            parsed = urllib.parse.urlparse(self._settings.tiktok_proxy)
            proxy: dict = {"server": f"{parsed.scheme}://{parsed.hostname}:{parsed.port}"}
            if parsed.username:
                proxy["username"] = urllib.parse.unquote(parsed.username)
            if parsed.password:
                proxy["password"] = urllib.parse.unquote(parsed.password)
            kwargs["proxies"] = [proxy]
        return kwargs

    async def fetch(self, video: VideoRef, request: ExtractionRequest,
                    *, progress: ProgressCallback) -> ProviderResult:
        try:
            from TikTokApi import TikTokApi
            from TikTokApi.tiktok import stealth_async
        except ImportError as exc:  # pragma: no cover - dependencia declarada
            raise ProviderUnavailable(f"TikTokApi no está instalado: {exc}") from exc

        comments: list[Comment] = []
        seen: set[str] = set()
        total_reported: int | None = None

        try:
            async with TikTokApi() as api:
                async def page_factory(context):
                    page = await context.new_page()
                    await stealth_async(page)
                    await page.goto(video.url, wait_until="domcontentloaded", timeout=30000)
                    wait_for_load_state = page.wait_for_load_state

                    async def wait_for_page(state=None, **kwargs):
                        # TikTok keeps background requests open indefinitely.
                        # TikTokApi waits for networkidle during session creation.
                        if state == "networkidle":
                            state = "domcontentloaded"
                        return await wait_for_load_state(state, **kwargs)

                    page.wait_for_load_state = wait_for_page
                    return page

                await api.create_sessions(
                    num_sessions=1,
                    sleep_after=3,
                    browser="chromium",
                    starting_url=video.url,
                    page_factory=page_factory,
                    override_browser_args=[
                        "--headless=new",
                        "--disable-blink-features=AutomationControlled",
                        "--disable-dev-shm-usage",
                    ],
                    ms_tokens=[self._settings.ms_token] if self._settings.ms_token else None,
                    **self._session_kwargs(),
                )

                async def page(url: str, params: dict) -> dict:
                    resp = await api.make_request(url=url, params=params)
                    if not resp:
                        raise ProviderUnavailable(
                            "TikTok devolvió respuesta vacía (bloqueo anti-bot). "
                            "Prueba con MS_TOKEN, desde IP residencial, un proxy, "
                            "o define APIFY_TOKEN para usar el respaldo."
                        )
                    if resp.get("status_code") != 0:
                        raise ProviderUnavailable(
                            f"TikTok rechazó la solicitud de comentarios "
                            f"(status_code={resp.get('status_code')})"
                        )
                    return resp

                total_reported = await self._fetch_top_level(
                    page, video, request, comments, seen, progress
                )
                if request.include_replies:
                    await self._fetch_replies(
                        page, video, request, comments, seen, progress, total_reported
                    )
        except ProviderUnavailable:
            raise
        except Exception as exc:
            raise ProviderUnavailable(f"{type(exc).__name__}: {exc}") from exc

        return ProviderResult(comments=comments, total_reported_by_tiktok=total_reported)

    async def _paginate(self, page, url: str, base_params: dict, *,
                        parent_id: str | None, cap: int, include_raw: bool,
                        comments: list[Comment], seen: set[str],
                        on_page) -> int | None:
        """Recorre páginas hasta agotar o llegar a `cap` (0 = sin tope).

        Devuelve el `total` que reporta TikTok en la última página vista.
        Tolera páginas repetidas/vacías: dos seguidas sin novedades = fin.
        """
        cursor: int | str = 0
        empty_pages = 0
        fetched_here = 0
        total: int | None = None
        while True:
            resp = await page(url, {**base_params, "count": _PAGE_SIZE, "cursor": cursor})
            total = resp.get("total", total)
            new = 0
            for raw in resp.get("comments") or []:
                cid = str(raw.get("cid") or "")
                if cid and cid not in seen:
                    seen.add(cid)
                    comments.append(
                        from_tiktok_raw(raw, parent_id=parent_id, include_raw=include_raw)
                    )
                    new += 1
                    fetched_here += 1
            on_page(total)
            if cap and fetched_here >= cap:
                break
            if not resp.get("has_more"):
                break
            next_cursor = resp.get("cursor")
            if next_cursor in (None, cursor) or new == 0:
                empty_pages += 1
                if empty_pages >= 2:
                    break
                cursor = int(cursor) + _PAGE_SIZE
            else:
                cursor = next_cursor
            await asyncio.sleep(_PAGE_DELAY_SECONDS)
        return total

    async def _fetch_top_level(self, page, video, request, comments, seen,
                               progress) -> int | None:
        cap = min(request.max_comments or self._settings.max_comments_cap,
                  self._settings.max_comments_cap)
        total = await self._paginate(
            page,
            "https://www.tiktok.com/api/comment/list/",
            {"aweme_id": video.video_id},
            parent_id=None,
            cap=cap,
            include_raw=request.include_raw,
            comments=comments,
            seen=seen,
            on_page=lambda t: progress(len(comments), t),
        )
        del comments[cap:]  # la última página puede pasarse del tope
        return total

    async def _fetch_replies(self, page, video, request, comments, seen,
                             progress, total_reported) -> None:
        parents = [c for c in list(comments) if c.reply_count > 0]
        for parent in parents:
            # Ojo: no usar Comment.replies() de la librería; en 7.3.6 pone como
            # item_id el ID del autor del comentario en vez del ID del video.
            await self._paginate(
                page,
                "https://www.tiktok.com/api/comment/list/reply/",
                {"item_id": video.video_id, "comment_id": parent.id},
                parent_id=parent.id,
                cap=request.max_replies_per_comment,
                include_raw=request.include_raw,
                comments=comments,
                seen=seen,
                on_page=lambda t: progress(len(comments), total_reported),
            )
