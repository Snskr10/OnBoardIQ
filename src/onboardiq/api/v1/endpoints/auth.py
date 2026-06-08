from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel

from onboardiq.api.dependencies import get_auth_service, get_rate_limiter, get_settings
from onboardiq.api.security import (
    create_access_token,
    create_refresh_token,
    decode_refresh_token,
    require_authenticated_user,
)
from onboardiq.config.settings import Settings
from onboardiq.db.database import (
    get_refresh_token,
    revoke_refresh_token,
    revoke_refresh_tokens_for_session,
    save_refresh_token,
)
from onboardiq.services.auth_service import AuthService
from onboardiq.services.rate_limiter import RateLimiterService

router = APIRouter(prefix="/auth", tags=["auth"])


class RegisterRequest(BaseModel):
    email: str
    password: str
    customer_id: Optional[str] = None


class RegisterResponse(BaseModel):
    user_id: str
    email: str
    customer_id: Optional[str] = None


class LoginRequest(BaseModel):
    email: str
    password: str


class LoginResponse(BaseModel):
    user_id: str
    email: str
    customer_id: Optional[str] = None
    session_id: str
    login_at_utc: str
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in_seconds: int


class LogoutRequest(BaseModel):
    session_id: str


class UserSessionsResponse(BaseModel):
    user_id: str
    sessions: list[dict]


class RefreshTokenRequest(BaseModel):
    refresh_token: str


class RefreshTokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in_seconds: int


@router.post("/register", response_model=RegisterResponse)
def register_user(
    payload: RegisterRequest,
    auth_service: AuthService = Depends(get_auth_service),
):
    try:
        created = auth_service.register_user(
            email=payload.email,
            password=payload.password,
            customer_id=payload.customer_id,
        )
        return RegisterResponse(**created)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Registration failed: {exc}")


@router.post("/login", response_model=LoginResponse)
def login_user(
    payload: LoginRequest,
    request: Request,
    auth_service: AuthService = Depends(get_auth_service),
    settings: Settings = Depends(get_settings),
    rate_limiter: RateLimiterService = Depends(get_rate_limiter),
):
    limiter_key = f"login:{payload.email.lower()}"
    if rate_limiter.is_limited(
        bucket_key=limiter_key,
        max_attempts=settings.login_max_attempts,
        window_seconds=settings.login_window_seconds,
    ):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed login attempts. Try again later.",
        )

    ip_address = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")
    data = auth_service.login_user(
        email=payload.email,
        password=payload.password,
        ip_address=ip_address,
        user_agent=user_agent,
    )
    if not data:
        rate_limiter.record_failure(
            bucket_key=limiter_key,
            window_seconds=settings.login_window_seconds,
        )
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    rate_limiter.clear(bucket_key=limiter_key)
    refresh_token, refresh_token_id, refresh_expires_at = create_refresh_token(
        subject=data["user_id"],
        session_id=data["session_id"],
        settings=settings,
    )
    save_refresh_token(
        token_id=refresh_token_id,
        user_id=data["user_id"],
        session_id=data["session_id"],
        expires_at_utc=refresh_expires_at,
    )
    access_token = create_access_token(
        subject=data["user_id"],
        settings=settings,
        extra_claims={"email": data["email"], "sid": data["session_id"]},
    )
    return LoginResponse(
        **data,
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in_seconds=settings.jwt_access_token_exp_minutes * 60,
    )


@router.post("/logout")
def logout_user(
    payload: LogoutRequest,
    auth_service: AuthService = Depends(get_auth_service),
    current_user: dict = Depends(require_authenticated_user),
):
    auth_service.logout_user(session_id=payload.session_id)
    revoke_refresh_tokens_for_session(payload.session_id)
    return {"status": "ok", "session_id": payload.session_id, "user_id": current_user["sub"]}


@router.get("/users/{user_id}/sessions", response_model=UserSessionsResponse)
def list_user_sessions(
    user_id: str,
    auth_service: AuthService = Depends(get_auth_service),
    current_user: dict = Depends(require_authenticated_user),
):
    if current_user.get("sub") != user_id:
        raise HTTPException(status_code=403, detail="Cannot access another user's sessions.")
    sessions = auth_service.list_user_sessions(user_id=user_id)
    return UserSessionsResponse(user_id=user_id, sessions=sessions)

@router.post("/refresh", response_model=RefreshTokenResponse)
def refresh_access_token(
    payload: RefreshTokenRequest,
    settings: Settings = Depends(get_settings),
):
    refresh_claims = decode_refresh_token(payload.refresh_token, settings)
    token_id = str(refresh_claims.get("jti", ""))
    user_id = str(refresh_claims.get("sub", ""))
    session_id = str(refresh_claims.get("sid", ""))
    if not token_id or not user_id or not session_id:
        raise HTTPException(status_code=401, detail="Malformed refresh token.")

    stored = get_refresh_token(token_id)
    if not stored:
        raise HTTPException(status_code=401, detail="Refresh token not recognized.")
    if stored.get("revoked_at_utc"):
        raise HTTPException(status_code=401, detail="Refresh token revoked.")
    expires_at = datetime.fromisoformat(str(stored["expires_at_utc"]))
    if expires_at <= datetime.now(timezone.utc):
        raise HTTPException(status_code=401, detail="Refresh token expired.")

    revoke_refresh_token(token_id)
    new_refresh_token, new_refresh_token_id, new_refresh_expires_at = create_refresh_token(
        subject=user_id,
        session_id=session_id,
        settings=settings,
    )
    save_refresh_token(
        token_id=new_refresh_token_id,
        user_id=user_id,
        session_id=session_id,
        expires_at_utc=new_refresh_expires_at,
    )
    access_token = create_access_token(
        subject=user_id,
        settings=settings,
        extra_claims={"sid": session_id},
    )
    return RefreshTokenResponse(
        access_token=access_token,
        refresh_token=new_refresh_token,
        expires_in_seconds=settings.jwt_access_token_exp_minutes * 60,
    )
