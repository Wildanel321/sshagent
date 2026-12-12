from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import ServiceContainer, get_container, get_db
from app.core.exceptions import AuthenticationError
from app.models.auth import User
from app.modules.auth.service import AuthService


def get_auth_service(container: ServiceContainer = Depends(get_container)) -> AuthService:
    return AuthService(container.settings)


async def get_current_user(
    authorization: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
    auth_service: AuthService = Depends(get_auth_service),
) -> User:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise AuthenticationError("Missing bearer token.")
    token = authorization.split(" ", 1)[1].strip()
    return await auth_service.get_user_from_access_token(db, token)


async def enforce_auth_rate_limit(
    request: Request,
    container: ServiceContainer = Depends(get_container),
) -> None:
    """Rate limit auth endpoints per client IP using Redis."""
    client_ip = request.client.host if request.client else "unknown"
    key = f"ratelimit:auth:{client_ip}"
    try:
        count = await container.redis.client.incr(key)
        if count == 1:
            await container.redis.client.expire(key, 60)
        if count > 30:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many authentication attempts. Please wait a minute.",
            )
    except HTTPException:
        raise
    except Exception:
        # Degrade gracefully if Redis is momentarily unavailable
        return
