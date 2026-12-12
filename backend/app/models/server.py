from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.types import JsonDict, TimestampMixin, UuidStr, new_uuid, utc_now


class Server(TimestampMixin, Base):
    __tablename__ = "servers"
    __table_args__ = (Index("ix_servers_user_name", "user_id", "name"),)

    id: Mapped[str] = mapped_column(UuidStr, primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        UuidStr, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    hostname: Mapped[str] = mapped_column(String(255), nullable=False)
    port: Mapped[int] = mapped_column(Integer, default=22, nullable=False)
    username: Mapped[str] = mapped_column(String(120), nullable=False)
    auth_type: Mapped[str] = mapped_column(String(32), nullable=False)  # key | password
    host_key_fingerprint: Mapped[str | None] = mapped_column(String(255), nullable=True)
    host_key_policy: Mapped[str] = mapped_column(String(32), default="tofu", nullable=False)
    os_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    os_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_supported_os: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="unknown", nullable=False)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JsonDict, default=dict, nullable=False
    )

    credential: Mapped["ServerCredential | None"] = relationship(
        back_populates="server", uselist=False, cascade="all, delete-orphan"
    )


class ServerCredential(TimestampMixin, Base):
    __tablename__ = "server_credentials"

    id: Mapped[str] = mapped_column(UuidStr, primary_key=True, default=new_uuid)
    server_id: Mapped[str] = mapped_column(
        UuidStr, ForeignKey("servers.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    encrypted_secret: Mapped[str] = mapped_column(Text, nullable=False)
    nonce: Mapped[str] = mapped_column(String(64), nullable=False)
    passphrase_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    passphrase_nonce: Mapped[str | None] = mapped_column(String(64), nullable=True)
    key_version: Mapped[str] = mapped_column(String(32), default="v1", nullable=False)

    server: Mapped["Server"] = relationship(back_populates="credential")


class ServerMemory(TimestampMixin, Base):
    __tablename__ = "server_memory"
    __table_args__ = (
        Index("ix_server_memory_server_cat_key", "server_id", "category", "memory_key"),
    )

    id: Mapped[str] = mapped_column(UuidStr, primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        UuidStr, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    server_id: Mapped[str] = mapped_column(
        UuidStr, ForeignKey("servers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    memory_key: Mapped[str] = mapped_column(String(160), nullable=False)
    value: Mapped[dict[str, Any]] = mapped_column(JsonDict, default=dict, nullable=False)
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    verified_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    is_stale: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class ServerSnapshot(Base):
    __tablename__ = "server_snapshots"
    __table_args__ = (Index("ix_server_snapshots_server_collected", "server_id", "collected_at"),)

    id: Mapped[str] = mapped_column(UuidStr, primary_key=True, default=new_uuid)
    server_id: Mapped[str] = mapped_column(
        UuidStr, ForeignKey("servers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    cpu_percent: Mapped[float | None] = mapped_column(Float, nullable=True)
    ram_used_mb: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ram_total_mb: Mapped[int | None] = mapped_column(Integer, nullable=True)
    swap_used_mb: Mapped[int | None] = mapped_column(Integer, nullable=True)
    swap_total_mb: Mapped[int | None] = mapped_column(Integer, nullable=True)
    disk_used_gb: Mapped[float | None] = mapped_column(Float, nullable=True)
    disk_total_gb: Mapped[float | None] = mapped_column(Float, nullable=True)
    net_rx_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    net_tx_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    load_1m: Mapped[float | None] = mapped_column(Float, nullable=True)
    load_5m: Mapped[float | None] = mapped_column(Float, nullable=True)
    load_15m: Mapped[float | None] = mapped_column(Float, nullable=True)
    uptime_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="online", nullable=False)
    raw_summary: Mapped[dict[str, Any]] = mapped_column(JsonDict, default=dict, nullable=False)
    collected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
