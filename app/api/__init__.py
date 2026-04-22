from fastapi import APIRouter

from app.api.routes import agent, auth, health

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router,  prefix="/auth")
api_router.include_router(agent.router, prefix="/agent", tags=["Agent"])