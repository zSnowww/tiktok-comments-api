"""Exportación CSV de un resultado de extracción."""
from __future__ import annotations

import csv
import io

from ..domain.models import ExtractionResult

_COLUMNS = [
    "id", "parent_id", "is_reply", "username", "nickname", "text",
    "like_count", "reply_count", "created_at", "profile_url",
]


def result_to_csv(result: ExtractionResult) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(_COLUMNS)
    for comment in result.comments:
        writer.writerow([
            comment.id,
            comment.parent_id or "",
            comment.is_reply,
            comment.author.username or "",
            comment.author.nickname or "",
            comment.text,
            comment.like_count,
            comment.reply_count,
            comment.created_at.isoformat() if comment.created_at else "",
            comment.author.profile_url or "",
        ])
    return buffer.getvalue()
