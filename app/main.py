from __future__ import annotations

import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api import api_router
from app.core.config import settings
from app.core.logger import logger, setup_logging
from app.core.redis_client import close_redis


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    logger.info(
        "app.starting",
        name=settings.app_name,
        version=settings.app_version,
        env=settings.app_env,
        model=settings.ollama_model,
    )
    yield
    await close_redis()
    logger.info("app.shutdown")


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="""
## Agent as a Service API v2 🤖

Production-ready multi-agent system with JWT auth, Redis persistence, and streaming.

### Agents
| Agent | Best for |
|-------|----------|
| `supervisor` | Auto-routes to the best specialist (default) |
| `research` | Web search, news, fact-finding |
| `coder` | Python execution, calculations, algorithms |
| `sql` | Database queries, data analysis |

### Auth
1. `POST /api/v1/auth/token` with `username=admin&password=secret123`
2. Copy the `access_token`
3. Click **Authorize** above and paste: `Bearer <token>`

### Execution Modes
| Mode | Use when |
|------|----------|
| `POST /agent/run` | Task < 30s, want to wait |
| `POST /agent/run-async` | Long task, check later |
| `GET /agent/stream/{id}` | Long task, watch tokens live (SSE) |

### Conversation Memory
Pass `session_id` in your request to enable memory across multiple calls.
    """,
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def request_logging_middleware(request: Request, call_next):
    request_id = str(uuid.uuid4())[:8]
    start      = time.perf_counter()
    response   = await call_next(request)
    duration   = round((time.perf_counter() - start) * 1000, 2)

    response.headers["X-Request-ID"]    = request_id
    response.headers["X-Response-Time"] = f"{duration}ms"

    logger.info(
        "http.request",
        method=request.method, path=request.url.path,
        status=response.status_code, duration_ms=duration,
    )
    return response


app.include_router(api_router, prefix="/api/v1")


@app.get("/", tags=["Root"], include_in_schema=False)
async def root():
    return {
        "service": settings.app_name,
        "version": settings.app_version,
        "docs":    "/docs",
        "health":  "/api/v1/health",
        "auth":    "POST /api/v1/auth/token",
    }