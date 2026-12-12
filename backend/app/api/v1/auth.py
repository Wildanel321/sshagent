from fastapi import APIRouter, Cookie, Depends, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import ServiceContainer, get_container, get_db
from app.core.exceptions import AuthenticationError
from app.models.auth import User
from app.modules.auth.dependencies import (
    enforce_auth_rate_limit,
    get_auth_service,
    get_current_user,
)
from app.modules.auth.schemas import (
    LoginRequest,
    PreferencesUpdateRequest,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)
from app.modules.auth.service import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])

REFRESH_COOKIE_NAME = "sshagent_refresh_token"


def _set_refresh_cookie(
    response: Response, refresh_token: str, container: ServiceContainer
) -> None:
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=refresh_token,
        httponly=True,
        secure=container.settings.cookie_secure,
        samesite="lax",
        max_age=container.settings.refresh_token_expire_days * 86400,
        path="/api/v1/auth",
    )


@router.post(
    "/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_auth_rate_limit)],
)
async def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
    container: ServiceContainer = Depends(get_container),
    auth_service: AuthService = Depends(get_auth_service),
) -> TokenResponse:
    ip = request.client.host if request.client else None
    ua = request.headers.get("user-agent")
    tokens = await auth_service.register(db, payload, ip_address=ip, user_agent=ua)
    _set_refresh_cookie(response, tokens.refresh_token, container)
    return tokens


@router.post(
    "/login",
    response_model=TokenResponse,
    dependencies=[Depends(enforce_auth_rate_limit)],
)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
    container: ServiceContainer = Depends(get_container),
    auth_service: AuthService = Depends(get_auth_service),
) -> TokenResponse:
    ip = request.client.host if request.client else None
    ua = request.headers.get("user-agent")
    tokens = await auth_service.login(db, payload, ip_address=ip, user_agent=ua)
    _set_refresh_cookie(response, tokens.refresh_token, container)
    return tokens


@router.post("/refresh", response_model=TokenResponse)
async def refresh_token(
    request: Request,
    response: Response,
    payload: RefreshRequest | None = None,
    cookie_token: str | None = Cookie(default=None, alias=REFRESH_COOKIE_NAME),
    db: AsyncSession = Depends(get_db),
    container: ServiceContainer = Depends(get_container),
    auth_service: AuthService = Depends(get_auth_service),
) -> TokenResponse:
    raw_token = (payload.refresh_token if payload else None) or cookie_token
    if not raw_token:
        raise AuthenticationError("Refresh token is required.")
    ip = request.client.host if request.client else None
    ua = request.headers.get("user-agent")
    tokens = await auth_service.refresh(db, raw_token, ip_address=ip, user_agent=ua)
    _set_refresh_cookie(response, tokens.refresh_token, container)
    return tokens


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    request: Request,
    response: Response,
    payload: RefreshRequest | None = None,
    cookie_token: str | None = Cookie(default=None, alias=REFRESH_COOKIE_NAME),
    db: AsyncSession = Depends(get_db),
    auth_service: AuthService = Depends(get_auth_service),
    current_user: User = Depends(get_current_user),
) -> None:
    raw_token = (payload.refresh_token if payload else None) or cookie_token
    ip = request.client.host if request.client else None
    await auth_service.logout(db, raw_token, user_id=current_user.id, ip_address=ip)
    response.delete_cookie(REFRESH_COOKIE_NAME, path="/api/v1/auth")


@router.get("/me", response_model=UserResponse)
async def get_me(current_user: User = Depends(get_current_user)) -> UserResponse:
    return UserResponse.model_validate(current_user)


@router.patch("/me/preferences", response_model=UserResponse)
async def update_preferences(
    payload: PreferencesUpdateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    auth_service: AuthService = Depends(get_auth_service),
) -> UserResponse:
    updated = await auth_service.update_preferences(db, current_user, payload.preferences)
    return UserResponse.model_validate(updated)
