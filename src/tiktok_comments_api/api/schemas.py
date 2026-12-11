"""Esquemas HTTP: el contrato público, separado de los modelos internos."""
from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field

from ..domain.models import (
    Backend,
    ExtractionRequest,
    ExtractionResult,
    Job,
)


class OutputFormat(StrEnum):
    JSON = "json"
    CSV = "csv"


class ExtractIn(BaseModel):
    """Body de POST /v1/comments."""

    url: str | None = Field(default=None, description="URL del video (larga o corta)")
    video_id: str | None = Field(default=None, description="ID numérico del video")
    max_comments: int = Field(default=0, ge=0, description="0 = todos")
    include_replies: bool = True
    max_replies_per_comment: int = Field(default=0, ge=0, description="0 = todas")
    backend: Backend = Backend.AUTO
    format: OutputFormat = OutputFormat.JSON
    include_raw: bool = False
    async_: bool = Field(default=False, alias="async",
                         description="true = devuelve job_id y trabaja en segundo plano")

    model_config = {"populate_by_name": True}

    def to_request(self) -> ExtractionRequest:
        video = self.url or self.video_id
        if not video:
            raise ValueError("Falta 'url' o 'video_id'")
        return ExtractionRequest(
            video=video,
            max_comments=self.max_comments,
            include_replies=self.include_replies,
            max_replies_per_comment=self.max_replies_per_comment,
            backend=self.backend,
            include_raw=self.include_raw,
        )


def comment_out(comment) -> dict[str, Any]:
    data = comment.model_dump(mode="json", exclude_none=True)
    data["is_reply"] = comment.is_reply
    data["author"] = {
        **comment.author.model_dump(mode="json", exclude_none=True),
        "profile_url": comment.author.profile_url,
    }
    return data


def result_out(result: ExtractionResult) -> dict[str, Any]:
    return {
        "video_id": result.video_id,
        "url": result.url,
        "backend": result.backend,
        "total_reported_by_tiktok": result.total_reported_by_tiktok,
        "count": result.count,
        "top_level_count": result.top_level_count,
        "reply_count": result.reply_count,
        "complete": result.complete,
        "took_seconds": result.took_seconds,
        "warnings": result.warnings,
        "comments": [comment_out(c) for c in result.comments],
    }


def job_out(job: Job) -> dict[str, Any]:
    return {
        "job_id": job.id,
        "status": job.status.value,
        "extracted": job.extracted,
        "total_reported_by_tiktok": job.total_reported_by_tiktok,
        "error": job.error,
    }
