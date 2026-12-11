"""Resolución de referencias a videos de TikTok.

Acepta URL larga, link corto (vm/vt.tiktok.com) o el ID numérico pelado.
Solo sigue redirecciones hacia dominios tiktok.com: nada de SSRF con URLs
arbitrarias que el cliente quiera que el servidor visite.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import httpx

from ..domain.errors import InvalidVideoReference

_VIDEO_ID_RE = re.compile(r"/(?:video|photo)/(\d{6,})")
_BARE_ID_RE = re.compile(r"^\d{6,}$")


@dataclass(frozen=True, slots=True)
class VideoRef:
    video_id: str
    url: str


def _is_tiktok_host(host: str | None) -> bool:
    return bool(host) and (host == "tiktok.com" or host.endswith(".tiktok.com"))


async def resolve_video_ref(value: str, *, client: httpx.AsyncClient | None = None) -> VideoRef:
    value = (value or "").strip()
    if _BARE_ID_RE.match(value):
        return VideoRef(value, f"https://www.tiktok.com/video/{value}")

    parsed = httpx.URL(value)
    if parsed.scheme not in ("http", "https") or not _is_tiktok_host(parsed.host):
        raise InvalidVideoReference(
            "Pásame una URL de TikTok o el ID numérico del video"
        )

    match = _VIDEO_ID_RE.search(value)
    if match:
        return VideoRef(match.group(1), value)

    owns_client = client is None
    client = client or httpx.AsyncClient(follow_redirects=True, timeout=20)
    try:
        response = await client.head(value, headers={"User-Agent": "Mozilla/5.0"})
        final = str(response.url)
    except httpx.HTTPError as exc:
        raise InvalidVideoReference(f"No pude resolver el link corto: {exc}") from exc
    finally:
        if owns_client:
            await client.aclose()

    if not _is_tiktok_host(httpx.URL(final).host):
        raise InvalidVideoReference("El link corto no termina en tiktok.com")
    match = _VIDEO_ID_RE.search(final)
    if not match:
        raise InvalidVideoReference(
            f"No pude sacar el ID del video desde {value} (terminó en {final})"
        )
    return VideoRef(match.group(1), final)
