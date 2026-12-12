from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import redact_secrets
from app.models.operations import AuditLog
from app.modules.audit.schemas import AuditLogResponse

SENSITIVE_KEYS = {
    "password",
    "passphrase",
    "secret",
    "private_key",
    "api_key",
    "apikey",
    "token",
    "refresh_token",
    "access_token",
    "content_secret",
}


def sanitize_args(raw: dict[str, Any] | None) -> dict[str, Any]:
    """Deep-sanitize arguments before writing to append-only audit storage."""
    if not raw:
        return {}
    cleaned: dict[str, Any] = {}
    for k, v in raw.items():
        if k.lower() in SENSITIVE_KEYS:
            cleaned[k] = "[REDACTED]"
        elif isinstance(v, dict):
            cleaned[k] = sanitize_args(v)
        elif isinstance(v, str):
            text = redact_secrets(v)
            cleaned[k] = text[:1000] + ("..." if len(text) > 1000 else "")
        else:
            cleaned[k] = v
    return cleaned


class AuditService:
    """Append-only audit ledger. No update or delete operations are exposed."""

    async def record(
        self,
        db: AsyncSession,
        *,
        user_id: str | None,
        server_id: str | None,
        operation: str,
        status: str,
        risk_level: int = 1,
        tool_name: str | None = None,
        args: dict[str, Any] | None = None,
        approval_id: str | None = None,
        duration_ms: int | None = None,
        error_details: str | None = None,
        ip_address: str | None = None,
        commit: bool = True,
    ) -> AuditLog:
        entry = AuditLog(
            user_id=user_id,
            server_id=server_id,
            operation=operation,
            tool_name=tool_name,
            sanitized_args=sanitize_args(args),
            risk_level=risk_level,
            approval_id=approval_id,
            status=status,
            duration_ms=duration_ms,
            error_details=redact_secrets(error_details)[:2000] if error_details else None,
            ip_address=ip_address,
        )
        db.add(entry)
        if commit:
            await db.commit()
            await db.refresh(entry)
        else:
            await db.flush()
        return entry

    async def list_logs(
        self,
        db: AsyncSession,
        user_id: str,
        server_id: str | None = None,
        limit: int = 100,
    ) -> list[AuditLogResponse]:
        stmt = select(AuditLog).where(AuditLog.user_id == user_id)
        if server_id:
            stmt = stmt.where(AuditLog.server_id == server_id)
        stmt = stmt.order_by(AuditLog.created_at.desc()).limit(min(limit, 500))
        rows = (await db.scalars(stmt)).all()
        return [AuditLogResponse.model_validate(r) for r in rows]
