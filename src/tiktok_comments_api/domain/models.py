"""Modelos del dominio: lo que la API promete, independiente del provider.

Los providers traducen el formato crudo de TikTok/Apify a estos modelos;
la capa HTTP solo serializa. Si mañana aparece otro provider, el contrato
público no cambia.
"""
from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class Backend(StrEnum):
    AUTO = "auto"
    BROWSER = "browser"
    TIKWM = "tikwm"
    TIKTOKAPI = "tiktokapi"
    APIFY = "apify"


class Author(BaseModel):
    username: str | None = None
    nickname: str | None = None
    user_id: str = ""
    sec_uid: str | None = None
    verified: bool = False
    avatar_url: str | None = None

    @property
    def profile_url(self) -> str | None:
        return f"https://www.tiktok.com/@{self.username}" if self.username else None


class Comment(BaseModel):
    id: str
    parent_id: str | None = None
    text: str = ""
    created_at: datetime | None = None
    create_time: int | None = None
    like_count: int = 0
    reply_count: int = 0
    is_pinned: bool = False
    author: Author = Field(default_factory=Author)
    raw: dict[str, Any] | None = None

    @property
    def is_reply(self) -> bool:
        return self.parent_id is not None


class ExtractionRequest(BaseModel):
    """Qué se quiere extraer. `0` significa "todos" en los límites."""

    video: str = Field(description="URL larga, link corto vm/vt.tiktok.com o ID numérico")
    max_comments: int = Field(default=0, ge=0, description="0 = todos los principales")
    include_replies: bool = True
    max_replies_per_comment: int = Field(default=0, ge=0, description="0 = todas")
    backend: Backend = Backend.AUTO
    include_raw: bool = False


class ExtractionResult(BaseModel):
    video_id: str
    url: str
    backend: str
    total_reported_by_tiktok: int | None = None
    complete: bool = True
    took_seconds: float = 0.0
    warnings: list[str] = Field(default_factory=list)
    comments: list[Comment] = Field(default_factory=list)

    @property
    def count(self) -> int:
        return len(self.comments)

    @property
    def top_level_count(self) -> int:
        return sum(1 for c in self.comments if not c.is_reply)

    @property
    def reply_count(self) -> int:
        return self.count - self.top_level_count


class JobStatus(StrEnum):
    RUNNING = "running"
    DONE = "done"
    ERROR = "error"


class Job(BaseModel):
    id: str
    status: JobStatus = JobStatus.RUNNING
    extracted: int = 0
    total_reported_by_tiktok: int | None = None
    error: str | None = None
    result: ExtractionResult | None = None
