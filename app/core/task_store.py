"""
Redis-backed task store with automatic TTL expiry.

Key schema:
  task:{task_id}   →  JSON-serialised AgentRunResponse   (TTL: TASK_TTL_SECONDS)

All methods are async and safe to call from multiple FastAPI workers.
"""
from __future__ import annotations

import json
from datetime import datetime
from typing import List, Optional

from app.core.config import settings
from app.core.logger import logger
from app.core.redis_client import get_redis
from app.models.schemas import AgentRunResponse, TaskStatus

_KEY_PREFIX = "task:"


def _key(task_id: str) -> str:
    return f"{_KEY_PREFIX}{task_id}"


def _serialize(record: AgentRunResponse) -> str:
    """Convert the Pydantic model to a JSON string for Redis storage."""
    return record.model_dump_json()


def _deserialize(raw: str) -> AgentRunResponse:
    """Reconstruct an AgentRunResponse from a stored JSON string."""
    return AgentRunResponse.model_validate_json(raw)


# ── Public API ────────────────────────────────────────────────────────────────

async def save_task(record: AgentRunResponse) -> None:
    """Persist *record* to Redis, setting TTL from config."""
    redis = await get_redis()
    await redis.set(
        _key(record.task_id),
        _serialize(record),
        ex=settings.task_ttl_seconds,
    )
    logger.debug("task_store.saved", task_id=record.task_id)


async def get_task(task_id: str) -> Optional[AgentRunResponse]:
    """Fetch a task by ID.  Returns None if not found or expired."""
    redis = await get_redis()
    raw = await redis.get(_key(task_id))
    if raw is None:
        return None
    return _deserialize(raw)


async def update_task(task_id: str, **fields) -> Optional[AgentRunResponse]:
    """
    Fetch, update specific fields, and re-save a task.
    Resets the TTL on each update so active tasks don't expire mid-run.
    """
    record = await get_task(task_id)
    if record is None:
        logger.warning("task_store.update_not_found", task_id=task_id)
        return None

    updated = record.model_copy(update=fields)
    await save_task(updated)
    return updated


async def list_tasks(limit: int = 50) -> List[AgentRunResponse]:
    """
    Scan Redis for all task keys and return a list, newest first.
    Note: SCAN is O(N) — for large datasets add a separate sorted-set index.
    """
    redis = await get_redis()
    keys: List[str] = []

    async for key in redis.scan_iter(f"{_KEY_PREFIX}*", count=200):
        keys.append(key)
        if len(keys) >= limit:
            break

    if not keys:
        return []

    raw_values = await redis.mget(*keys)
    tasks = []
    for raw in raw_values:
        if raw:
            try:
                tasks.append(_deserialize(raw))
            except Exception as exc:
                logger.warning("task_store.deserialize_error", error=str(exc))

    return sorted(tasks, key=lambda t: t.created_at, reverse=True)
