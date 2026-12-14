import time

from fastapi.testclient import TestClient

from conftest import FakeProvider
from tiktok_comments_api.api.app import create_app
from tiktok_comments_api.config import Settings

VIDEO = "https://www.tiktok.com/@scout2015/video/6718335390845095173"


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["backends"] == ["tiktokapi"]


def test_extract_json(client):
    r = client.get("/v1/comments", params={"url": VIDEO})
    assert r.status_code == 200
    data = r.json()
    assert data["video_id"] == "6718335390845095173"
    assert data["count"] == 3
    assert data["top_level_count"] == 2
    assert data["reply_count"] == 1
    assert data["comments"][0]["author"]["profile_url"] == "https://www.tiktok.com/@ana"
    assert data["comments"][2]["is_reply"] is True
    assert data["complete"] is True  # el total reportado incluye la respuesta


def test_web_app(client):
    response = client.get("/app")
    assert response.status_code == 200
    assert 'id="form"' in response.text
    assert '/v1/comments' in response.text


def test_extract_csv(client):
    r = client.post("/v1/comments", json={"url": VIDEO, "format": "csv"})
    assert r.status_code == 200
    lines = r.text.strip().splitlines()
    assert lines[0].startswith("id,parent_id,is_reply,username")
    assert len(lines) == 4


def test_missing_video_is_400(client):
    assert client.post("/v1/comments", json={}).status_code == 400
    assert client.get("/v1/comments", params={"url": "https://example.com/x"}).status_code == 400


def test_async_job_flow(client):
    r = client.post("/v1/comments", json={"url": VIDEO, "async": True})
    assert r.status_code == 202
    job_id = r.json()["job_id"]
    for _ in range(50):
        status = client.get(f"/v1/jobs/{job_id}").json()
        if status["status"] == "done":
            break
        time.sleep(0.05)
    assert status["status"] == "done"
    assert status["extracted"] == 3
    result = client.get(f"/v1/jobs/{job_id}/result").json()
    assert result["count"] == 3


def test_unknown_job_is_404(client):
    assert client.get("/v1/jobs/nope").status_code == 404


def test_api_key_required_when_configured():
    app = create_app(Settings(api_key="secreto"), providers={"tiktokapi": FakeProvider()})
    client = TestClient(app)
    assert client.get("/health").status_code == 200
    assert client.get("/v1/comments", params={"url": VIDEO}).status_code == 401
    ok = client.get("/v1/comments", params={"url": VIDEO},
                    headers={"X-API-Key": "secreto"})
    assert ok.status_code == 200


def test_provider_failure_is_502_with_detail():
    app = create_app(Settings(), providers={"tiktokapi": FakeProvider(fail=True)})
    client = TestClient(app)
    r = client.get("/v1/comments", params={"url": VIDEO})
    assert r.status_code == 502
    assert "bloqueo simulado" in r.json()["error"]


def test_download_saved_csv(client, tmp_path, monkeypatch):
    monkeypatch.setenv("EXPORTS_DIR", str(tmp_path))
    name = "tiktok-comments-7717447722831187220.csv"
    (tmp_path / name).write_text("id,text\n1,hola\n", encoding="utf-8")
    response = client.get("/exports/7717447722831187220.csv")
    assert response.status_code == 200
    assert response.text == "id,text\n1,hola\n"
    assert name in response.headers["content-disposition"]
    assert client.get("/exports/123456.csv").status_code == 404


def test_rate_limit_per_ip_and_global():
    settings = Settings(
        rate_limit_per_minute=2,
        rate_limit_global_per_minute=3,
        trust_cf_connecting_ip=True,
    )
    client = TestClient(create_app(settings, providers={"tiktokapi": FakeProvider()}))
    url = "/v1/comments?video_id=6718335390845095173"
    first = {"CF-Connecting-IP": "203.0.113.1"}
    second = {"CF-Connecting-IP": "203.0.113.2"}
    assert client.get(url, headers=first).status_code == 200
    assert client.get(url, headers=first).status_code == 200
    limited = client.get(url, headers=first)
    assert limited.status_code == 429
    assert int(limited.headers["retry-after"]) >= 1
    assert client.get(url, headers=second).status_code == 200
    assert client.get(url, headers=second).status_code == 429
    assert client.get("/health").status_code == 200
