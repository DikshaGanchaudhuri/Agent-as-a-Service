"""
JWT authentication helpers.

Flow:
  1. Client POST /auth/token  { username, password }
  2. Server validates creds, returns signed JWT
  3. Client sends  Authorization: Bearer <token>  on every request
  4. FastAPI dependency `require_auth` validates the token
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from passlib.context import CryptContext

from app.core.config import settings
from app.core.logger import logger

# ── Password hashing ──────────────────────────────────────────────────────────
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# ── HTTP Bearer scheme ────────────────────────────────────────────────────────
_bearer_scheme = HTTPBearer(auto_error=False)

# ── Token creation ────────────────────────────────────────────────────────────

def create_access_token(username: str) -> str:
    """Sign and return a JWT for *username*."""
    expire = datetime.now(timezone.utc) + timedelta(
        minutes=settings.jwt_expire_minutes
    )
    payload = {"sub": username, "exp": expire}
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)

# ── User validation ───────────────────────────────────────────────────────────

def authenticate_user(username: str, password: str) -> Optional[str]:
    """
    Validate username + password against DEMO_USERS config.
    Returns the username on success, None on failure.

    In production: query a real database, compare hashed passwords.
    """
    users = settings.users_dict
    if username in users and users[username] == password:
        return username
    return None

# ── FastAPI dependency ────────────────────────────────────────────────────────

async def require_auth(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme),
) -> str:
    """
    FastAPI dependency — add to any endpoint to require a valid JWT.

    Usage:
        @router.get("/protected")
        async def endpoint(username: str = Depends(require_auth)):
            ...
    """
    _401 = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or missing authentication token.",
        headers={"WWW-Authenticate": "Bearer"},
    )

    if not credentials:
        raise _401

    try:
        payload = jwt.decode(
            credentials.credentials,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
        username: str = payload.get("sub", "")
        if not username:
            raise _401
        return username

    except JWTError as exc:
        logger.warning("auth.jwt_invalid", error=str(exc))
        raise _401
