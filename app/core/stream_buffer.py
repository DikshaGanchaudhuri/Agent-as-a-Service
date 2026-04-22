"""
Redis-backed streaming token buffer.

When a task runs with stream=True:
  1. Each token is appended to a Redis list:  stream:{task_id}
  2. A sentinel value "__DONE__" is pushed when the stream ends.
  3. The SSE endpoint reads from this list and pushes tokens to the client.

Key schema:
  stream:{task_id}  →  Redis list of token strings  (TTL: STREAM_TTL_SECONDS)
"""
from __future__ import annotations

import asyncio

from app.core.config import settings
from app.core.redis_client import get_redis

_KEY_PREFIX = "stream:"
_SENTINEL   = "__DONE__"
_POLL_INTERVAL = 0.05


def _key(task_id: str) -> str:
    return f"{_KEY_PREFIX}{task_id}"


async def push_token(task_id: str, token: str) -> None:
    """Append a token string to the stream buffer for *task_id*."""
    redis = await get_redis()
    await redis.rpush(_key(task_id), token)
    await redis.expire(_key(task_id), settings.stream_ttl_seconds)


async def mark_done(task_id: str) -> None:
    """Signal that the stream is finished by pushing the sentinel value."""
    redis = await get_redis()
    await redis.rpush(_key(task_id), _SENTINEL)
    await redis.expire(_key(task_id), settings.stream_ttl_seconds)


async def read_stream(task_id: str):
    """
    Async generator that yields tokens from the buffer until __DONE__.
    Clients poll this via the SSE endpoint.
    """
    redis  = await get_redis()
    cursor = 0

    while True:
        tokens = await redis.lrange(_key(task_id), cursor, -1)

        for token in tokens:
            cursor += 1
            if token == _SENTINEL:
                return
            yield token

        if not tokens:
            await asyncio.sleep(_POLL_INTERVAL)
