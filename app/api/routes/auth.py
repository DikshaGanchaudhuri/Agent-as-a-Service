"""
POST /auth/token  — exchange username+password for a JWT.
"""
from fastapi import APIRouter, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from fastapi import Depends
from pydantic import BaseModel

from app.core.auth import authenticate_user, create_access_token
from app.core.logger import logger

router = APIRouter(tags=["Auth"])


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_minutes: int


@router.post(
    "/token",
    response_model=TokenResponse,
    summary="Get JWT access token",
    description=(
        "Exchange your username and password for a signed JWT.\n\n"
        "**Demo credentials:** `admin` / `secret123`\n\n"
        "Include the token in subsequent requests as:\n"
        "`Authorization: Bearer <token>`"
    ),
)
async def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
) -> TokenResponse:
    username = authenticate_user(form_data.username, form_data.password)

    if not username:
        logger.warning("auth.login_failed", username=form_data.username)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = create_access_token(username)
    logger.info("auth.login_success", username=username)

    from app.core.config import settings
    return TokenResponse(
        access_token=token,
        expires_in_minutes=settings.jwt_expire_minutes,
    )
