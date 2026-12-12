import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import AuthenticationError, ConflictError
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.models.auth import User, UserSession
from app.models.operations import AuditLog
from app.modules.auth.schemas import LoginRequest, RegisterRequest, TokenResponse, UserResponse


def _ensure_aware(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt


class AuthService:
    """Handles user lifecycle, credential verification, and rotating DB refresh sessions."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def register(
        self,
        db: AsyncSession,
        payload: RegisterRequest,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> TokenResponse:
        normalized_email = payload.email.strip().lower()
        existing = await db.scalar(select(User).where(User.email == normalized_email))
        if existing is not None:
            raise ConflictError("An account with this email already exists.")

        user = User(
            email=normalized_email,
            full_name=payload.full_name.strip(),
            password_hash=hash_password(payload.password),
            role="admin",
            is_active=True,
            preferences={},
        )
        db.add(user)
        await db.flush()

        tokens = await self._issue_session_tokens(
            db=db,
            user=user,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        db.add(
            AuditLog(
                user_id=user.id,
                operation="auth.register",
                sanitized_args={"email": normalized_email},
                risk_level=1,
                status="success",
                ip_address=ip_address,
            )
        )
        await db.commit()
        await db.refresh(user)
        return tokens

    async def login(
        self,
        db: AsyncSession,
        payload: LoginRequest,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> TokenResponse:
        normalized_email = payload.email.strip().lower()
        user = await db.scalar(select(User).where(User.email == normalized_email))
        if user is None or not verify_password(payload.password, user.password_hash):
            db.add(
                AuditLog(
                    user_id=user.id if user else None,
                    operation="auth.login",
                    sanitized_args={"email": normalized_email},
                    risk_level=1,
                    status="failed",
                    error_details="Invalid credentials",
                    ip_address=ip_address,
                )
            )
            await db.commit()
            raise AuthenticationError("Invalid email or password.")

        if not user.is_active:
            raise AuthenticationError("User account is disabled.")

        tokens = await self._issue_session_tokens(
            db=db,
            user=user,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        db.add(
            AuditLog(
                user_id=user.id,
                operation="auth.login",
                sanitized_args={"email": normalized_email},
                risk_level=1,
                status="success",
                ip_address=ip_address,
            )
        )
        await db.commit()
        return tokens

    async def refresh(
        self,
        db: AsyncSession,
        raw_refresh_token: str,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> TokenResponse:
        token_hash = hash_token(raw_refresh_token)
        session = await db.scalar(
            select(UserSession).where(UserSession.refresh_token_hash == token_hash)
        )
        now = datetime.now(UTC)
        if session is None or session.revoked_at is not None:
            raise AuthenticationError("Invalid or revoked refresh session.")
        if _ensure_aware(session.expires_at) <= now:
            raise AuthenticationError("Refresh session expired.")

        user = await db.get(User, session.user_id)
        if user is None or not user.is_active:
            raise AuthenticationError("User account is inactive or missing.")

        # Rotate refresh token on every refresh to limit replay window.
        session.revoked_at = now
        tokens = await self._issue_session_tokens(
            db=db,
            user=user,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        await db.commit()
        return tokens

    async def logout(
        self,
        db: AsyncSession,
        raw_refresh_token: str | None,
        user_id: str | None = None,
        ip_address: str | None = None,
    ) -> None:
        if raw_refresh_token:
            token_hash = hash_token(raw_refresh_token)
            session = await db.scalar(
                select(UserSession).where(UserSession.refresh_token_hash == token_hash)
            )
            if session is not None and session.revoked_at is None:
                session.revoked_at = datetime.now(UTC)
        if user_id:
            db.add(
                AuditLog(
                    user_id=user_id,
                    operation="auth.logout",
                    sanitized_args={},
                    risk_level=1,
                    status="success",
                    ip_address=ip_address,
                )
            )
        await db.commit()

    async def get_user_from_access_token(self, db: AsyncSession, token: str) -> User:
        payload = decode_access_token(
            token,
            secret_key=self._settings.jwt_secret_key,
            algorithm=self._settings.jwt_algorithm,
        )
        user_id = str(payload["sub"])
        user = await db.get(User, user_id)
        if user is None or not user.is_active:
            raise AuthenticationError("User account is inactive or missing.")
        return user

    async def update_preferences(
        self, db: AsyncSession, user: User, preferences: dict[str, Any]
    ) -> User:
        # Store only safe JSON-serializable user preferences; reject secret-like keys.
        forbidden = {"password", "private_key", "api_key", "secret", "token"}
        cleaned = {k: v for k, v in preferences.items() if k.lower() not in forbidden}
        merged = {**user.preferences, **cleaned}
        user.preferences = merged
        await db.commit()
        await db.refresh(user)
        return user

    async def _issue_session_tokens(
        self,
        db: AsyncSession,
        user: User,
        ip_address: str | None,
        user_agent: str | None,
    ) -> TokenResponse:
        raw_refresh = secrets.token_urlsafe(48)
        expires_at = datetime.now(UTC) + timedelta(days=self._settings.refresh_token_expire_days)
        db.add(
            UserSession(
                user_id=user.id,
                refresh_token_hash=hash_token(raw_refresh),
                user_agent=user_agent[:512] if user_agent else None,
                ip_address=ip_address[:64] if ip_address else None,
                expires_at=expires_at,
            )
        )
        access_token = create_access_token(
            subject=user.id,
            secret_key=self._settings.jwt_secret_key,
            algorithm=self._settings.jwt_algorithm,
            expires_minutes=self._settings.access_token_expire_minutes,
            extra_claims={"role": user.role},
        )
        return TokenResponse(
            access_token=access_token,
            refresh_token=raw_refresh,
            expires_in=self._settings.access_token_expire_minutes * 60,
            user=UserResponse.model_validate(user),
        )
