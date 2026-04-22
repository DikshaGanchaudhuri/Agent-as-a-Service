"""
Redis-backed conversation memory.

Key schema:
  memory:{session_id}  →  JSON list of {role, content, timestamp}
                          TTL: MEMORY_TTL_SECONDS (reset on every append)

Usage:
    history = await load_history(session_id)
    await append_message(session_id, "user",      "What is 2+2?")
    await append_message(session_id, "assistant", "4")
"""
from __future__ import annotations

import json
from datetime import datetime
from typing import List

from app.core.config import settings
from app.core.redis_client import get_redis
from app.models.schemas import ConversationHistory, ConversationMessage

_KEY_PREFIX = "memory:"
_MAX_MESSAGES = 40


def _key(session_id: str) -> str:
    return f"{_KEY_PREFIX}{session_id}"


async def load_history(session_id: str) -> List[dict]:
    """
    Return the conversation history as a list of {role, content} dicts
    suitable for passing directly to LangChain/LangGraph as message history.
    Returns an empty list if no history exists.
    """
    redis = await get_redis()
    raw = await redis.get(_key(session_id))
    if not raw:
        return []
    messages: list = json.loads(raw)
    # Return only the last MAX_MESSAGES to prevent context overflow
    return messages[-_MAX_MESSAGES:]


async def append_message(session_id: str, role: str, content: str) -> None:
    """
    Append a new message to the session history and reset the TTL.
    role must be "user" or "assistant".
    """
    redis = await get_redis()
    raw = await redis.get(_key(session_id))
    messages: list = json.loads(raw) if raw else []

    messages.append({
        "role": role,
        "content": content,
        "timestamp": datetime.utcnow().isoformat(),
    })

    if len(messages) > _MAX_MESSAGES:
        messages = messages[-_MAX_MESSAGES:]

    await redis.set(
        _key(session_id),
        json.dumps(messages),
        ex=settings.memory_ttl_seconds,
    )


async def clear_history(session_id: str) -> None:
    """Delete the entire conversation history for a session."""
    redis = await get_redis()
    await redis.delete(_key(session_id))


async def get_conversation(session_id: str) -> ConversationHistory:
    """Return a structured ConversationHistory response model."""
    messages_raw = await load_history(session_id)
    messages = [
        ConversationMessage(
            role=m["role"],
            content=m["content"],
            timestamp=datetime.fromisoformat(m["timestamp"]),
        )
        for m in messages_raw
    ]
    return ConversationHistory(
        session_id=session_id,
        messages=messages,
        total=len(messages),
    )
