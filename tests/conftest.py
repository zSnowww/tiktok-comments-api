import pytest
from fastapi.testclient import TestClient

from tiktok_comments_api.api.app import create_app
from tiktok_comments_api.config import Settings
from tiktok_comments_api.domain.errors import ProviderUnavailable
from tiktok_comments_api.domain.models import Author, Comment
from tiktok_comments_api.providers.base import ProviderResult


class FakeProvider:
    name = "tiktokapi"

    def __init__(self, *, fail: bool = False):
        self.fail = fail
        self.calls = 0

    async def fetch(self, video, request, *, progress):
        self.calls += 1
        if self.fail:
            raise ProviderUnavailable("bloqueo simulado")
        comments = [
            Comment(id="1", text="primero", like_count=10, reply_count=1,
                    author=Author(username="ana", nickname="Ana")),
            Comment(id="2", text="segundo", like_count=3,
                    author=Author(username="pepe")),
            Comment(id="3", parent_id="1", text="respuesta",
                    author=Author(username="luis")),
        ]
        progress(len(comments), 3)
        return ProviderResult(comments=comments, total_reported_by_tiktok=3)


@pytest.fixture
def fake_provider() -> FakeProvider:
    return FakeProvider()


@pytest.fixture
def client(fake_provider) -> TestClient:
    app = create_app(Settings(), providers={"tiktokapi": fake_provider})
    return TestClient(app)
