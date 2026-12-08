from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.config import get_settings
from app.services.auth_service import (
    create_access_token,
    is_auth_enabled,
    verify_access_token,
    verify_pin,
)

router = APIRouter(prefix="/api/v1/auth", tags=["Auth"])


class PinLoginRequest(BaseModel):
    pin: str = Field(..., min_length=1, max_length=128)


class AuthStatusResponse(BaseModel):
    auth_enabled: bool
    authenticated: bool


class PinLoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


@router.get("/status", response_model=AuthStatusResponse)
def auth_status(request: Request) -> AuthStatusResponse:
    settings = get_settings()
    enabled = is_auth_enabled(settings)
    if not enabled:
        return AuthStatusResponse(auth_enabled=False, authenticated=True)

    auth_header = request.headers.get("Authorization", "")
    token = auth_header[7:].strip() if auth_header.lower().startswith("bearer ") else ""
    return AuthStatusResponse(
        auth_enabled=True,
        authenticated=verify_access_token(token, settings),
    )


@router.post("/login", response_model=PinLoginResponse)
def auth_login(payload: PinLoginRequest) -> PinLoginResponse:
    settings = get_settings()
    if not is_auth_enabled(settings):
        return PinLoginResponse(access_token="local-dev-no-pin")
    if not verify_pin(payload.pin, settings):
        raise HTTPException(status_code=401, detail="PIN salah. Silakan coba lagi.")
    return PinLoginResponse(access_token=create_access_token(settings))
