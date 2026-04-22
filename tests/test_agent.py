"""Agent endpoint tests — mocks agent, Redis, and Ollama."""
import pytest
import json
from unittest.mock import AsyncMock, patch, MagicMock

_FAKE_RESULT = {
    "result":     "The answer is 42.",
    "steps":      [{"type": "tool_call", "tool": "calculate", "input": {"expression": "6*7"}}],
    "agent_used": "CoderAgent (via supervisor)",
    "success":    True,
}


def _auth_headers(client, monkeypatch=None):
    """Helper: get JWT headers by logging in."""
    return {}  # Will be set in each test


@pytest.fixture
def auth_token(client):
    """Synchronous fixture workaround — we'll use a helper in each test."""
    return None


async def get_token(client) -> str:
    r = await client.post(
        "/api/v1/auth/token",
        data={"username": "admin", "password": "secret123"},
    )
    return r.json()["access_token"]


@pytest.mark.asyncio
async def test_sync_run_success(client):
    token = await get_token(client)
    headers = {"Authorization": f"Bearer {token}"}

    with patch("app.api.routes.agent.agent_graph.run", new_callable=AsyncMock) as mock_run, \
         patch("app.api.routes.agent.mem.load_history",  new_callable=AsyncMock) as mock_hist, \
         patch("app.api.routes.agent.task_store.save_task", new_callable=AsyncMock):

        mock_run.return_value  = _FAKE_RESULT
        mock_hist.return_value = []

        r = await client.post(
            "/api/v1/agent/run",
            json={"task": "What is 6 * 7?", "task_type": "general"},
            headers=headers,
        )

    assert r.status_code == 200
    body = r.json()
    assert body["status"]     == "completed"
    assert body["result"]     == "The answer is 42."
    assert body["agent_used"] == "CoderAgent (via supervisor)"


@pytest.mark.asyncio
async def test_validation_error_empty_task(client):
    token = await get_token(client)
    r = await client.post(
        "/api/v1/agent/run",
        json={"task": ""},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r.status_code == 422


@pytest.mark.asyncio
async def test_async_run_returns_202(client):
    token = await get_token(client)

    with patch("app.api.routes.agent.task_store.save_task", new_callable=AsyncMock):
        r = await client.post(
            "/api/v1/agent/run-async",
            json={"task": "Summarise AI news", "task_type": "research"},
            headers={"Authorization": f"Bearer {token}"},
        )

    assert r.status_code == 202
    body = r.json()
    assert "task_id" in body
    assert body["status"] == "pending"


@pytest.mark.asyncio
async def test_get_task_not_found(client):
    token = await get_token(client)

    with patch("app.api.routes.agent.task_store.get_task", new_callable=AsyncMock) as mock:
        mock.return_value = None
        r = await client.get(
            "/api/v1/agent/task/does-not-exist",
            headers={"Authorization": f"Bearer {token}"},
        )

    assert r.status_code == 404


@pytest.mark.asyncio
async def test_list_tasks(client):
    token = await get_token(client)

    with patch("app.api.routes.agent.task_store.list_tasks", new_callable=AsyncMock) as mock:
        mock.return_value = []
        r = await client.get(
            "/api/v1/agent/tasks",
            headers={"Authorization": f"Bearer {token}"},
        )

    assert r.status_code == 200
    assert "tasks" in r.json()


@pytest.mark.asyncio
async def test_health_shape(client):
    with patch("app.api.routes.health.get_redis", new_callable=AsyncMock) as mock_redis:
        mock_redis.return_value = AsyncMock(ping=AsyncMock(return_value=True))
        r = await client.get("/api/v1/health")

    assert r.status_code == 200
    body = r.json()
    assert "status"          in body
    assert "redis_connected" in body
    assert "version"         in body
