import pytest


@pytest.mark.asyncio
async def test_root(client):
    r = await client.get("/")
    assert r.status_code == 200
    assert "docs" in r.json()


@pytest.mark.asyncio
async def test_health_shape(client):
    r = await client.get("/api/v1/health")
    assert r.status_code == 200
    body = r.json()
    assert "status"  in body
    assert "version" in body
    assert "model"   in body
