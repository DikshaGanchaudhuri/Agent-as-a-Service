from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

class TaskType(str, Enum):
    RESEARCH  = "research"
    SUMMARIZE = "summarize"
    GENERAL   = "general"
    WORKFLOW  = "workflow"
    CODE      = "code"
    SQL       = "sql"


class TaskStatus(str, Enum):
    PENDING   = "pending"
    RUNNING   = "running"
    COMPLETED = "completed"
    FAILED    = "failed"


class AgentType(str, Enum):
    SUPERVISOR = "supervisor"
    RESEARCH   = "research"
    CODER      = "coder"
    SQL        = "sql"

class AgentRunRequest(BaseModel):
    task: str = Field(..., min_length=1, max_length=4000)
    task_type: TaskType        = Field(default=TaskType.GENERAL)
    agent: AgentType           = Field(default=AgentType.SUPERVISOR)
    session_id: Optional[str]  = Field(
        default=None,
        description="Pass a session_id to enable conversation memory.",
    )
    context: Optional[Dict[str, Any]] = None
    stream: bool = Field(
        default=False,
        description="If true, use GET /agent/stream/{task_id} for token-by-token output.",
    )

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "task": "Search for the latest AI breakthroughs and summarise top 3.",
                    "task_type": "research",
                    "agent": "supervisor",
                    "session_id": "user-abc-session-1",
                    "stream": False,
                }
            ]
        }
    }

class AgentRunResponse(BaseModel):
    task_id:          str              = Field(default_factory=lambda: str(uuid.uuid4()))
    status:           TaskStatus
    task:             str
    agent_used:       Optional[str]    = None
    result:           Optional[str]    = None
    steps:            Optional[List[Dict[str, Any]]] = None
    error:            Optional[str]    = None
    session_id:       Optional[str]    = None
    created_at:       datetime         = Field(default_factory=datetime.utcnow)
    completed_at:     Optional[datetime] = None
    duration_seconds: Optional[float]  = None


class AsyncTaskResponse(BaseModel):
    task_id:    str
    status:     TaskStatus
    message:    str
    stream_url: Optional[str] = None


class HealthResponse(BaseModel):
    status:          str
    version:         str
    environment:     str
    ollama_connected: bool
    redis_connected: bool
    model:           str


class ConversationMessage(BaseModel):
    role:      str
    content:   str
    timestamp: datetime


class ConversationHistory(BaseModel):
    session_id: str
    messages:   List[ConversationMessage]
    total:      int