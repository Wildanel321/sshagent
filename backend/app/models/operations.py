from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.types import JsonDict, UuidStr, new_uuid, utc_now


class TerminalSession(Base):
    __tablename__ = "terminal_sessions"

    id: Mapped[str] = mapped_column(UuidStr, primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        UuidStr, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    server_id: Mapped[str] = mapped_column(
        UuidStr, ForeignKey("servers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    cols: Mapped[int] = mapped_column(Integer, default=120, nullable=False)
    rows: Mapped[int] = mapped_column(Integer, default=32, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class FileOperation(Base):
    __tablename__ = "file_operations"

    id: Mapped[str] = mapped_column(UuidStr, primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        UuidStr, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    server_id: Mapped[str] = mapped_column(
        UuidStr, ForeignKey("servers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    operation: Mapped[str] = mapped_column(String(64), nullable=False)
    remote_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    target_path: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    bytes_transferred: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    backup_path: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_logs_user_created", "user_id", "created_at"),
        Index("ix_audit_logs_server_created", "server_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(UuidStr, primary_key=True, default=new_uuid)
    user_id: Mapped[str | None] = mapped_column(
        UuidStr, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    server_id: Mapped[str | None] = mapped_column(
        UuidStr, ForeignKey("servers.id", ondelete="SET NULL"), nullable=True, index=True
    )
    operation: Mapped[str] = mapped_column(String(120), nullable=False)
    tool_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    sanitized_args: Mapped[dict[str, Any]] = mapped_column(JsonDict, default=dict, nullable=False)
    risk_level: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    approval_id: Mapped[str | None] = mapped_column(
        UuidStr, ForeignKey("approvals.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_details: Mapped[str | None] = mapped_column(Text, nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
