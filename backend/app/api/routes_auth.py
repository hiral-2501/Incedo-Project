"""Authentication and RBAC routes."""

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from app.core.security import (
    UserContext,
    authenticate_user,
    create_access_token,
    get_current_user,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


class LoginRequest(BaseModel):
    username: str
    password: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    username: str
    role: str
    allowed_collections: list[str]


@router.post("/login", response_model=LoginResponse)
async def login(req: LoginRequest):
    user = authenticate_user(req.username, req.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
        )
    token = create_access_token(user)
    return LoginResponse(
        access_token=token,
        username=user.username,
        role=user.role.value,
        allowed_collections=user.allowed_collections,
    )


@router.get("/me", response_model=UserContext)
async def me(user: UserContext = Depends(get_current_user)):
    return user
