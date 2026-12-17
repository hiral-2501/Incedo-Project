"""Authentication, JWT token management, and Role-Based Access Control (RBAC)."""

from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import List, Optional

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from app.core.config import settings


class Role(str, Enum):
    ADMIN = "admin"
    ANALYST = "analyst"
    VIEWER = "viewer"


class UserContext(BaseModel):
    username: str
    role: Role
    allowed_collections: List[str] = ["*"]


_bearer_scheme = HTTPBearer(auto_error=False)


def _get_user_store() -> dict[str, dict]:
    return {
        settings.ADMIN_USERNAME: {
            "password": settings.ADMIN_PASSWORD,
            "role": Role.ADMIN,
            "allowed_collections": ["*"],
        },
        settings.ANALYST_USERNAME: {
            "password": settings.ANALYST_PASSWORD,
            "role": Role.ANALYST,
            "allowed_collections": ["general", "engineering", "security", "hr", "default"],
        },
        settings.VIEWER_USERNAME: {
            "password": settings.VIEWER_PASSWORD,
            "role": Role.VIEWER,
            "allowed_collections": ["general", "default"],
        },
    }


def authenticate_user(username: str, password: str) -> Optional[UserContext]:
    users = _get_user_store()
    record = users.get(username)
    if not record or record["password"] != password:
        return None
    return UserContext(
        username=username,
        role=record["role"],
        allowed_collections=record["allowed_collections"],
    )


def create_access_token(user: UserContext) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.JWT_EXPIRE_MINUTES)
    payload = {
        "sub": user.username,
        "role": user.role.value,
        "allowed_collections": user.allowed_collections,
        "exp": expire,
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> UserContext:
    try:
        payload = jwt.decode(
            token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM]
        )
        return UserContext(
            username=payload["sub"],
            role=Role(payload["role"]),
            allowed_collections=payload.get("allowed_collections", ["*"]),
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
        ) from exc


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme),
) -> UserContext:
    if not settings.AUTH_ENABLED:
        return UserContext(username="anonymous", role=Role.ADMIN, allowed_collections=["*"])
    if not credentials:
        # Allow seamless demo access as analyst if no header is passed when in dev,
        # OR enforce strict auth when header is provided. Wait: for enterprise RBAC
        # we should support both strict Bearer tokens AND a configurable dev fallback?
        # No, let's check: if AUTH_ENABLED is true and no token is supplied,
        # return 401 so RBAC is genuinely enforced, and provide a quick demo login in UI!
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Provide a Bearer token.",
        )
    return decode_access_token(credentials.credentials)


def require_roles(*roles: Role):
    async def _role_checker(user: UserContext = Depends(get_current_user)) -> UserContext:
        if user.role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{user.role.value}' does not have permission for this action.",
            )
        return user

    return _role_checker


def can_access_collection(user: UserContext, collection: str) -> bool:
    if "*" in user.allowed_collections or user.role == Role.ADMIN:
        return True
    return collection in user.allowed_collections
