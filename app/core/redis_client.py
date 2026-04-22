"""
Async Redis client — single shared connection pool for the whole app.

Usage anywhere in the codebase:
    from app.core.redis_client import get_redis
    redis = await get_redis()
    await redis.set("key", "value", ex=3600)
"""
from __future__ import annotations

import redis.asyncio as aioredis
from app.core.config import settings
from app.core.logger import logger

_redis_pool: aioredis.Redis | None = None


async def get_redis() -> aioredis.Redis:
    """Return the shared Redis connection (creates it on first call)."""
    global _redis_pool
    if _redis_pool is None:
        _redis_pool = aioredis.from_url(
            settings.redis_url,
            encoding="utf-8",
            decode_responses=True,  # always return str, not bytes
        )
        logger.info("redis.connected", url=settings.redis_url)
    return _redis_pool


async def close_redis() -> None:
    """Cleanly close the Redis connection at app shutdown."""
    global _redis_pool
    if _redis_pool:
        await _redis_pool.aclose()
        _redis_pool = None
        logger.info("redis.closed")
