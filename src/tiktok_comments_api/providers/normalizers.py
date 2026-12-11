"""Traducción de formatos crudos (TikTok / Apify) a modelos del dominio."""
from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from ..domain.models import Author, Comment


def _from_unix(ts: Any) -> datetime | None:
    try:
        return datetime.fromtimestamp(int(ts), tz=UTC)
    except (TypeError, ValueError, OSError):
        return None


def from_tiktok_raw(raw: dict, *, parent_id: str | None = None,
                    include_raw: bool = False) -> Comment:
    """Comentario del endpoint interno de TikTok (/api/comment/list/)."""
    user = raw.get("user") or {}
    avatar = user.get("avatar_thumb") or user.get("avatar_medium") or {}
    urls = avatar.get("url_list") if isinstance(avatar, dict) else None
    return Comment(
        id=str(raw.get("cid") or raw.get("id") or ""),
        parent_id=parent_id,
        text=raw.get("text") or "",
        created_at=_from_unix(raw.get("create_time")),
        create_time=raw.get("create_time"),
        like_count=raw.get("digg_count", 0) or 0,
        reply_count=raw.get("reply_comment_total", 0) or 0,
        is_pinned=bool(raw.get("stick_position") or raw.get("author_pin")),
        author=Author(
            username=user.get("unique_id"),
            nickname=user.get("nickname"),
            user_id=str(user.get("uid") or ""),
            sec_uid=user.get("sec_uid"),
            verified=bool(user.get("verified") or user.get("custom_verify")),
            avatar_url=urls[0] if urls else None,
        ),
        raw=raw if include_raw else None,
    )


def from_apify_row(row: dict, *, include_raw: bool = False) -> Comment:
    """Fila de un actor de Apify (los nombres varían según el actor)."""
    parent = row.get("repliesToId") or row.get("parentCommentId") or row.get("parent_id")
    author_meta = row.get("authorMeta") or {}
    username = (
        row.get("uniqueId") or row.get("authorUniqueId")
        or author_meta.get("name") or row.get("username")
    )
    ts = row.get("createTime") or row.get("create_time")
    created = _from_unix(ts)
    if created is None and row.get("createTimeISO"):
        try:
            created = datetime.fromisoformat(str(row["createTimeISO"]).replace("Z", "+00:00"))
        except ValueError:
            created = None
    return Comment(
        id=str(row.get("cid") or row.get("id") or row.get("commentId") or ""),
        parent_id=str(parent) if parent else None,
        text=row.get("text") or "",
        created_at=created,
        create_time=ts if isinstance(ts, int) else None,
        like_count=row.get("diggCount", row.get("likeCount", 0)) or 0,
        reply_count=row.get("replyCommentTotal", row.get("replyCount", 0)) or 0,
        is_pinned=bool(row.get("pinned") or row.get("isPinned")),
        author=Author(
            username=username,
            nickname=row.get("nickname") or author_meta.get("nickName"),
            user_id=str(row.get("uid") or row.get("authorId") or ""),
            sec_uid=row.get("secUid"),
            verified=bool(row.get("verified")),
            avatar_url=row.get("avatarThumb") or row.get("avatarUrl"),
        ),
        raw=row if include_raw else None,
    )


def from_tikwm_raw(raw: dict, *, parent_id: str | None = None,
                   include_raw: bool = False) -> Comment:
    """Comentario del endpoint público de TikWM."""
    user = raw.get("user") or {}
    return Comment(
        id=str(raw.get("id") or ""),
        parent_id=parent_id,
        text=raw.get("text") or "",
        created_at=_from_unix(raw.get("create_time")),
        create_time=raw.get("create_time"),
        like_count=raw.get("digg_count", 0) or 0,
        reply_count=raw.get("reply_total", 0) or 0,
        is_pinned=bool(raw.get("is_pinned")),
        author=Author(
            username=user.get("unique_id"),
            nickname=user.get("nickname"),
            user_id=str(user.get("id") or ""),
            sec_uid=user.get("sec_uid"),
            verified=bool(user.get("verified")),
            avatar_url=user.get("avatar"),
        ),
        raw=raw if include_raw else None,
    )
