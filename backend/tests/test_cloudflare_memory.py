import httpx
import pytest

from app import food_memory
from test_commerce import auth, context


@pytest.fixture
def cloud(monkeypatch):
    monkeypatch.setenv("TWIGGY_EMBEDDING_PROVIDER", "cloudflare")
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "a" * 32)
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "synthetic-test-token")

    def unexpected():
        pytest.fail("Cloud mode attempted to initialize the local model")

    monkeypatch.setattr(food_memory, "embedding_model", unexpected)


def test_cloud_version_does_not_search_local_chunks(context, cloud, monkeypatch):
    client, _ = context
    headers = auth(client)
    path = "/api/food-memory"
    payload = {"kind": "dish", "value": "Paneer", "sentiment": "like"}

    monkeypatch.setenv("TWIGGY_EMBEDDING_PROVIDER", "local")
    with monkeypatch.context() as local:
        local.setattr(food_memory, "embed", lambda _: [1.0] * 384)
        saved = client.post(path, headers=headers, json=payload)
    assert saved.status_code == 200

    monkeypatch.setenv("TWIGGY_EMBEDDING_PROVIDER", "cloudflare")
    assert client.get(path + "/search", headers=headers, params={"q": "Paneer"}).json() == {"matches": []}

    def upstream(url, *, headers, json, timeout):
        assert url.endswith("/ai/run/@cf/baai/bge-m3")
        assert headers["Authorization"] == "Bearer synthetic-test-token"
        assert len(json["text"]) == 1
        return httpx.Response(200, json={
            "success": True, "result": {"shape": [1, 1024], "data": [[1.0] * 1024]},
        }, request=httpx.Request("POST", url))

    monkeypatch.setattr(food_memory.httpx, "post", upstream)
    updated = client.post(path, headers=headers, json=payload)
    assert updated.status_code == 200
    assert updated.json()["id"] == saved.json()["id"]
    matches = client.get(path + "/search", headers=headers, params={"q": "Paneer"}).json()["matches"]
    assert len(matches) == 1 and matches[0]["score"] == 1.0
    assert food_memory.CLOUDFLARE_VERSION in client.get(path + "/export", headers=headers).text

    def throttled(url, **kwargs):
        return httpx.Response(429, text="private upstream details", request=httpx.Request("POST", url))

    monkeypatch.setattr(food_memory.httpx, "post", throttled)
    refused = client.post(path, headers=headers, json=payload | {"sentiment": "dislike"})
    assert refused.status_code == 503
    assert "private upstream details" not in refused.text
    assert client.get(path, headers=headers).json()["preferences"][0]["sentiment"] == "like"
