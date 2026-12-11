import asyncio

import pytest

from conftest import FakeProvider
from tiktok_comments_api.config import Settings
from tiktok_comments_api.domain.errors import ExtractionFailed, InvalidVideoReference
from tiktok_comments_api.domain.models import Backend, ExtractionRequest
from tiktok_comments_api.providers.normalizers import from_apify_row, from_tiktok_raw
from tiktok_comments_api.providers.tikwm_provider import TikwmProvider
from tiktok_comments_api.services.extraction import ExtractionService
from tiktok_comments_api.utils.urls import resolve_video_ref
from tiktok_comments_api.utils.urls import VideoRef


def test_resolve_long_url_and_bare_id():
    ref = asyncio.run(resolve_video_ref("https://www.tiktok.com/@x/video/1234567890123?a=1"))
    assert ref.video_id == "1234567890123"
    ref = asyncio.run(resolve_video_ref("1234567890123"))
    assert ref.url.endswith("/video/1234567890123")


def test_resolve_rejects_foreign_hosts():
    with pytest.raises(InvalidVideoReference):
        asyncio.run(resolve_video_ref("https://example.com/video/1234567890123"))
    with pytest.raises(InvalidVideoReference):
        asyncio.run(resolve_video_ref("no-es-un-video"))


def test_normalize_tiktok_raw():
    c = from_tiktok_raw({
        "cid": "111", "text": "hola", "create_time": 1700000000,
        "digg_count": 5, "reply_comment_total": 2,
        "user": {"unique_id": "pepe", "nickname": "Pepe", "uid": "9", "sec_uid": "MS4w",
                 "avatar_thumb": {"url_list": ["https://x/y.jpg"]}},
    })
    assert c.author.profile_url == "https://www.tiktok.com/@pepe"
    assert c.created_at.year == 2023
    assert not c.is_reply


def test_normalize_apify_row_reply():
    c = from_apify_row({"cid": "222", "text": "r", "diggCount": 1,
                        "uniqueId": "ana", "repliesToId": "111",
                        "createTimeISO": "2026-01-01T00:00:00Z"})
    assert c.is_reply and c.parent_id == "111"


def test_settings_validation():
    with pytest.raises(ValueError):
        Settings(port=0).validate()
    with pytest.raises(ValueError):
        Settings(max_concurrent_extractions=0).validate()


def test_fallback_to_second_provider():
    service = ExtractionService(
        Settings(),
        providers={"tiktokapi": FakeProvider(fail=True), "apify": _NamedFake("apify")},
    )
    result = asyncio.run(service.extract(ExtractionRequest(video="1234567890123")))
    assert result.backend == "apify"
    assert result.warnings and "tiktokapi" in result.warnings[0]


def test_unavailable_backend_fails_cleanly():
    service = ExtractionService(Settings(), providers={"tiktokapi": FakeProvider()})
    with pytest.raises(ExtractionFailed):
        asyncio.run(service.extract(
            ExtractionRequest(video="1234567890123", backend=Backend.APIFY)
        ))


class _NamedFake(FakeProvider):
    def __init__(self, name: str):
        super().__init__()
        self.name = name


def test_settings_from_env(monkeypatch):
    monkeypatch.setenv("PORT", "9999")
    monkeypatch.setenv("MAX_CONCURRENT_EXTRACTIONS", "3")
    settings = Settings.from_env()
    assert settings.port == 9999
    assert settings.max_concurrent_extractions == 3
    assert settings.apify_actor == "clockworks~tiktok-comments-scraper"


def test_tikwm_paginates_and_fetches_replies():
    provider = TikwmProvider(Settings())
    calls = []

    async def fake_get(_client, path, params):
        calls.append((path, params.copy()))
        if path == "reply":
            return {"comments": [{"id": "r1", "text": "respuesta", "user": {}}],
                    "hasMore": False, "cursor": 1}
        if params["cursor"] == 0:
            return {"comments": [{"id": "c1", "text": "primero", "reply_total": 1,
                                  "user": {"unique_id": "ana"}}],
                    "total": 2, "hasMore": True, "cursor": 1}
        return {"comments": [{"id": "c2", "text": "segundo", "user": {}}],
                "total": 2, "hasMore": False, "cursor": 2}

    provider._get = fake_get
    result = asyncio.run(provider.fetch(
        VideoRef("7717447722831187220", "https://www.tiktok.com/video/7717447722831187220"),
        ExtractionRequest(video="7717447722831187220"),
        progress=lambda _count, _total: None,
    ))
    assert [c.id for c in result.comments] == ["c1", "c2", "r1"]
    assert result.comments[-1].parent_id == "c1"
    assert result.total_reported_by_tiktok == 2
    assert calls[-1][1]["video_id"] == "7717447722831187220"
