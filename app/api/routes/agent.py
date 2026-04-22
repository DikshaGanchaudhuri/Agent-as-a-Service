"""
Agent REST endpoints — v2.

New in v2:
  - JWT authentication on all endpoints
  - Redis task store (replaces in-memory dict)
  - Conversation memory via session_id
  - Streaming SSE endpoint
  - Agent routing (supervisor / research / coder / sql)
"""
from __future__ import annotations

import asyncio
import uuid
from datetime import datetime
from typing import Any, Dict

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sse_starlette.sse import EventSourceResponse

from app.agent.graph import agent_graph
from app.core.auth import require_auth
from app.core.logger import logger
from app.core import memory as mem
from app.core import task_store
from app.core.stream_buffer import mark_done, push_token, read_stream
from app.models.schemas import (
    AgentRunRequest,
    AgentRunResponse,
    AsyncTaskResponse,
    ConversationHistory,
    TaskStatus,
)

router = APIRouter()

async def _execute_task(task_id: str, request: AgentRunRequest) -> None:
    """Runs in the background; writes results to Redis when done."""
    start = datetime.utcnow()
    await task_store.update_task(task_id, status=TaskStatus.RUNNING)

    # Load conversation history if session_id provided
    history = []
    if request.session_id:
        history = await mem.load_history(request.session_id)

    try:
        agent_result = await agent_graph.run(
            task=request.task,
            agent_type=request.agent,
            history=history,
            context=request.context,
        )
        end = datetime.utcnow()

        await task_store.update_task(
            task_id,
            status           = TaskStatus.COMPLETED,
            result           = agent_result["result"],
            steps            = agent_result["steps"],
            agent_used       = agent_result["agent_used"],
            completed_at     = end,
            duration_seconds = (end - start).total_seconds(),
        )

        if request.session_id:
            await mem.append_message(request.session_id, "user",      request.task)
            await mem.append_message(request.session_id, "assistant", agent_result["result"])

    except Exception as exc:
        await task_store.update_task(
            task_id,
            status       = TaskStatus.FAILED,
            error        = str(exc),
            completed_at = datetime.utcnow(),
        )
        logger.error("task.background.failed", task_id=task_id, error=str(exc))


async def _execute_streaming_task(task_id: str, request: AgentRunRequest) -> None:
    """
    Like _execute_task but pushes tokens to the Redis stream buffer
    in real-time so the SSE endpoint can relay them to the client.
    """
    start = datetime.utcnow()
    await task_store.update_task(task_id, status=TaskStatus.RUNNING)

    history = []
    if request.session_id:
        history = await mem.load_history(request.session_id)

    full_result = []

    try:
        async for chunk in agent_graph.stream(
            task=request.task,
            agent_type=request.agent,
            history=history,
            context=request.context,
        ):
            if chunk["type"] in ("token", "tool", "tool_result"):
                await push_token(task_id, chunk["data"])
                full_result.append(chunk["data"])

        await mark_done(task_id)
        end = datetime.utcnow()

        final_text = "".join(full_result)
        await task_store.update_task(
            task_id,
            status           = TaskStatus.COMPLETED,
            result           = final_text,
            completed_at     = end,
            duration_seconds = (end - start).total_seconds(),
        )

        if request.session_id:
            await mem.append_message(request.session_id, "user",      request.task)
            await mem.append_message(request.session_id, "assistant", final_text)

    except Exception as exc:
        await mark_done(task_id)
        await task_store.update_task(
            task_id,
            status       = TaskStatus.FAILED,
            error        = str(exc),
            completed_at = datetime.utcnow(),
        )
        logger.error("streaming_task.failed", task_id=task_id, error=str(exc))

@router.post(
    "/run",
    response_model=AgentRunResponse,
    status_code=status.HTTP_200_OK,
    summary="Run agent — synchronous",
    description=(
        "Submit a task and **wait** for the full result. "
        "Pass `session_id` to enable conversation memory across calls. "
        "Requires: `Authorization: Bearer <token>`."
    ),
)
async def run_agent_sync(
    request: AgentRunRequest,
    username: str = Depends(require_auth),
) -> AgentRunResponse:
    task_id = str(uuid.uuid4())
    start   = datetime.utcnow()

    logger.info(
        "api.run_sync",
        task_id=task_id,
        user=username,
        agent=request.agent,
        task_type=request.task_type,
    )

    history = []
    if request.session_id:
        history = await mem.load_history(request.session_id)

    try:
        agent_result = await agent_graph.run(
            task=request.task,
            agent_type=request.agent,
            history=history,
            context=request.context,
        )
        end = datetime.utcnow()

        if request.session_id:
            await mem.append_message(request.session_id, "user",      request.task)
            await mem.append_message(request.session_id, "assistant", agent_result["result"])

        record = AgentRunResponse(
            task_id          = task_id,
            status           = TaskStatus.COMPLETED,
            task             = request.task,
            agent_used       = agent_result["agent_used"],
            result           = agent_result["result"],
            steps            = agent_result["steps"],
            session_id       = request.session_id,
            created_at       = start,
            completed_at     = end,
            duration_seconds = (end - start).total_seconds(),
        )
        await task_store.save_task(record)
        return record

    except Exception as exc:
        logger.error("api.run_sync.failed", task_id=task_id, error=str(exc))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Agent execution failed: {exc}",
        )

@router.post(
    "/run-async",
    response_model=AsyncTaskResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Run agent — asynchronous",
    description=(
        "Queue a task. Returns `task_id` immediately. "
        "Poll `GET /agent/task/{task_id}` or stream with `GET /agent/stream/{task_id}`."
    ),
)
async def run_agent_async(
    request: AgentRunRequest,
    background_tasks: BackgroundTasks,
    username: str = Depends(require_auth),
) -> AsyncTaskResponse:
    task_id = str(uuid.uuid4())

    record = AgentRunResponse(
        task_id    = task_id,
        status     = TaskStatus.PENDING,
        task       = request.task,
        session_id = request.session_id,
        created_at = datetime.utcnow(),
    )
    await task_store.save_task(record)

    if request.stream:
        background_tasks.add_task(_execute_streaming_task, task_id, request)
        stream_url = f"/api/v1/agent/stream/{task_id}"
    else:
        background_tasks.add_task(_execute_task, task_id, request)
        stream_url = None

    logger.info("api.run_async.queued", task_id=task_id, user=username, stream=request.stream)

    return AsyncTaskResponse(
        task_id    = task_id,
        status     = TaskStatus.PENDING,
        message    = f"Task queued. {'Stream: ' + stream_url if stream_url else 'Poll: /api/v1/agent/task/' + task_id}",
        stream_url = stream_url,
    )

@router.get(
    "/stream/{task_id}",
    summary="Stream task output (SSE)",
    description=(
        "**Server-Sent Events** endpoint. Connect to this URL after posting to "
        "`/run-async` with `stream=true` to receive tokens in real-time.\n\n"
        "Each event has `data:` containing a JSON object: "
        "`{\"type\": \"token\"|\"tool\"|\"done\", \"data\": \"...\"}` \n\n"
        "The stream closes automatically when the agent finishes."
    ),
)
async def stream_task(
    task_id: str,
    username: str = Depends(require_auth),
) -> EventSourceResponse:
    # Verify task exists
    record = await task_store.get_task(task_id)
    if record is None:
        raise HTTPException(status_code=404, detail=f"Task '{task_id}' not found.")

    async def event_generator():
        import json
        async for token in read_stream(task_id):
            yield {"data": json.dumps({"type": "token", "data": token})}
        yield {"data": json.dumps({"type": "done", "data": ""})}

    return EventSourceResponse(event_generator())

@router.get(
    "/task/{task_id}",
    response_model=AgentRunResponse,
    summary="Get task status / result",
)
async def get_task(
    task_id: str,
    username: str = Depends(require_auth),
) -> AgentRunResponse:
    record = await task_store.get_task(task_id)
    if record is None:
        raise HTTPException(status_code=404, detail=f"Task '{task_id}' not found.")
    return record

@router.get(
    "/tasks",
    summary="List recent tasks",
    description="Returns up to 50 most recent tasks from Redis.",
)
async def list_tasks(
    limit: int = 50,
    username: str = Depends(require_auth),
) -> Dict[str, Any]:
    tasks = await task_store.list_tasks(limit=limit)
    return {
        "total": len(tasks),
        "tasks": [
            {
                "task_id":          t.task_id,
                "status":           t.status,
                "agent_used":       t.agent_used,
                "task_preview":     t.task[:80] + "…" if len(t.task) > 80 else t.task,
                "created_at":       t.created_at,
                "duration_seconds": t.duration_seconds,
            }
            for t in tasks
        ],
    }

@router.get(
    "/conversation/{session_id}",
    response_model=ConversationHistory,
    summary="Get conversation history",
    description="Retrieve all messages for a session (conversation memory).",
)
async def get_conversation(
    session_id: str,
    username: str = Depends(require_auth),
) -> ConversationHistory:
    return await mem.get_conversation(session_id)

@router.delete(
    "/conversation/{session_id}",
    summary="Clear conversation history",
    description="Delete all messages for a session.",
)
async def clear_conversation(
    session_id: str,
    username: str = Depends(require_auth),
) -> Dict[str, str]:
    await mem.clear_history(session_id)
    return {"message": f"Conversation history cleared for session '{session_id}'."}