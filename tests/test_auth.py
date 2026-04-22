import pytest


@pytest.mark.asyncio
async def test_login_success(client):
    r = await client.post(
        "/api/v1/auth/token",
        data={"username": "admin", "password": "secret123"},
    )
    assert r.status_code == 200
    body = r.json()
    assert "access_token" in body
    assert body["token_type"] == "bearer"


@pytest.mark.asyncio
async def test_login_wrong_password(client):
    r = await client.post(
        "/api/v1/auth/token",
        data={"username": "admin", "password": "wrongpassword"},
    )
    assert r.status_code == 401


@pytest.mark.asyncio
async def test_protected_route_no_token(client):
    r = await client.post(
        "/api/v1/agent/run",
        json={"task": "hello"},
    )
    assert r.status_code == 401


@pytest.mark.asyncio
async def test_protected_route_bad_token(client):
    r = await client.post(
        "/api/v1/agent/run",
        json={"task": "hello"},
        headers={"Authorization": "Bearer totally_fake_token"},
    )
    assert r.status_code == 401
