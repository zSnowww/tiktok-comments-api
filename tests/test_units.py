import asyncio

import httpx
import pytest

from conftest import FakeProvider
from tiktok_comments_api.config import Settings
from tiktok_comments_api.domain.errors import (
    ExtractionFailed,
    InvalidVideoReference,
    JobCapacityExceeded,
)
from tiktok_comments_api.domain.models import (
    Backend,
    ExtractionRequest,
    ExtractionResult,
    JobStatus,
)
from tiktok_comments_api.providers.base import ProviderResult
from tiktok_comments_api.providers.browser_provider import _Collector
from tiktok_comments_api.providers.normalizers import from_apify_row, from_tiktok_raw
from tiktok_comments_api.providers.tikwm_provider import TikwmProvider
from tiktok_comments_api.services.extraction import ExtractionService
from tiktok_comments_api.services.jobs import JobService, SQLiteJobStore
from tiktok_comments_api.utils.urls import VideoRef, resolve_video_ref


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


def test_browser_collector_deduplicates_and_assigns_reply_parent():
    collector = _Collector("1234567890123", ExtractionRequest(video="1234567890123"),
                           lambda n, t: None)

    class Response:
        def __init__(self, url, data):
            self.url, self.data = url, data

        async def json(self):
            return self.data

    top = Response("https://www.tiktok.com/api/comment/list/?aweme_id=1234567890123",
                   {"status_code": 0, "total": 2, "has_more": 0,
                    "comments": [{"cid": "c1", "text": "hola"}]})
    reply = Response("https://www.tiktok.com/api/comment/list/reply/?comment_id=c1",
                     {"status_code": 0, "comments": [{"cid": "r1", "text": "respuesta"}]})
    asyncio.run(collector._consume(top, "/api/comment/list/"))
    asyncio.run(collector._consume(top, "/api/comment/list/"))
    asyncio.run(collector._consume(reply, "/api/comment/list/reply/"))
    assert collector.top_count == 1
    assert len(collector.comments) == 2
    assert collector.comments["r1"].parent_id == "c1"


def test_auto_keeps_more_complete_fallback_result():
    class Partial:
        name = "browser"

        async def fetch(self, video, request, *, progress):
            return ProviderResult([from_tiktok_raw({"cid": "c1"})], complete=False)

    class Full:
        name = "tikwm"

        async def fetch(self, video, request, *, progress):
            return ProviderResult([from_tiktok_raw({"cid": "c1"}),
                                   from_tiktok_raw({"cid": "c2"})], complete=True)

    service = ExtractionService(Settings(), providers={"browser": Partial(), "tikwm": Full()})
    result = asyncio.run(service.extract(ExtractionRequest(video="1234567890123")))
    assert result.backend == "browser+tikwm"
    assert result.complete
    assert len(result.comments) == 2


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


def test_sqlite_jobs_survive_restart(tmp_path):
    path = str(tmp_path / "jobs.sqlite3")
    store = SQLiteJobStore(path)
    job = store.create()
    job.status = JobStatus.DONE
    job.extracted = 7
    job.result = ExtractionResult(video_id="123456", url="https://www.tiktok.com/video/123456",
                                  backend="tikwm")
    store.save(job)
    restarted = SQLiteJobStore(path)
    assert restarted.get(job.id).status is JobStatus.DONE
    assert restarted.get(job.id).extracted == 7
    assert restarted.get(job.id).result.video_id == "123456"

    interrupted = restarted.create()
    again = SQLiteJobStore(path)
    assert again.get(interrupted.id).status is JobStatus.ERROR
    assert "reinicio" in again.get(interrupted.id).error


def test_tikwm_retries_http_429(monkeypatch):
    attempts = 0

    def respond(request):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(429, headers={"Retry-After": "1"})
        return httpx.Response(200, json={"code": 0, "data": {"comments": []}})

    async def no_wait(_delay):
        return None

    monkeypatch.setattr("tiktok_comments_api.providers.tikwm_provider.asyncio.sleep", no_wait)
    provider = TikwmProvider(Settings())

    async def run():
        async with httpx.AsyncClient(
            base_url="https://www.tikwm.com/api/comment/",
            transport=httpx.MockTransport(respond),
        ) as client:
            return await provider._get(client, "list", {"url": "123456"})

    assert asyncio.run(run()) == {"comments": []}
    assert attempts == 2


def test_async_job_queue_has_capacity_limit():
    class SlowExtraction:
        async def extract(self, _request, *, progress):
            await asyncio.Event().wait()

    async def run():
        jobs = JobService(SlowExtraction(), max_pending_jobs=1)
        request = ExtractionRequest(video="1234567890123")
        jobs.start(request)
        with pytest.raises(JobCapacityExceeded):
            jobs.start(request)
        for task in jobs._tasks:
            task.cancel()
        await asyncio.gather(*jobs._tasks, return_exceptions=True)

    asyncio.run(run())
