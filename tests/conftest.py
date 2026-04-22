"""Shared pytest fixtures for v2."""
import pytest
from unittest.mock import AsyncMock, patch
from httpx import ASGITransport, AsyncClient

from app.main import app


@pytest.fixture
async def client():
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as ac:
        yield ac


@pytest.fixture
def mock_redis():
    """Mock Redis so tests don't need a real Redis instance."""
    with patch("app.core.redis_client._redis_pool") as mock:
        mock_instance = AsyncMock()
        mock_instance.get.return_value = None
        mock_instance.set.return_value = True
        mock_instance.ping.return_value = True
        mock_instance.mget.return_value = []
        mock.__bool__ = lambda s: True
        yield mock_instance
