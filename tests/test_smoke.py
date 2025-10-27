import pytest

@pytest.mark.asyncio
async def test_openapi(async_client):
    r = await async_client.get("/openapi.json")
    assert r.status_code == 200
    assert "paths" in r.json()

@pytest.mark.asyncio
async def test_root(async_client):
    r = await async_client.get("/")
    assert r.status_code in (200, 404)
    if r.status_code == 200:
        assert "message" in r.json()

@pytest.mark.asyncio
async def test_cors_preflight(async_client):
    headers = {
        "Origin": "http://example.com",
        "Access-Control-Request-Method": "GET",
    }
    r = await async_client.options("/openapi.json", headers=headers)
    assert r.status_code in (200, 204)
