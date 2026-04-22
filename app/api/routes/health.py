import httpx
from fastapi import APIRouter

from app.core.config import settings
from app.core.logger import logger
from app.core.redis_client import get_redis
from app.models.schemas import HealthResponse

router = APIRouter()

@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Health check",
    tags=["Health"],
    description="Checks Ollama and Redis connectivity.",
)
async def health_check() -> HealthResponse:
    ollama_ok = False
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.get(f"{settings.ollama_base_url}/api/tags")
            ollama_ok = resp.status_code == 200
    except Exception as exc:
        logger.warning("health.ollama_unreachable", error=str(exc))

    redis_ok = False
    try:
        redis = await get_redis()
        await redis.ping()
        redis_ok = True
    except Exception as exc:
        logger.warning("health.redis_unreachable", error=str(exc))

    return HealthResponse(
        status          = "healthy" if (ollama_ok and redis_ok) else "degraded",
        version         = settings.app_version,
        environment     = settings.app_env,
        ollama_connected= ollama_ok,
        redis_connected = redis_ok,
        model           = settings.ollama_model,
    )