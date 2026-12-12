from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class ServerCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    hostname: str = Field(min_length=1, max_length=255)
    port: int = Field(default=22, ge=1, le=65535)
    username: str = Field(min_length=1, max_length=120)
    auth_type: Literal["key", "password"]
    secret: str = Field(min_length=1)
    passphrase: str | None = None
    host_key_fingerprint: str | None = None
    host_key_policy: Literal["tofu", "strict"] = "tofu"


class ServerUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    hostname: str | None = Field(default=None, min_length=1, max_length=255)
    port: int | None = Field(default=None, ge=1, le=65535)
    username: str | None = Field(default=None, min_length=1, max_length=120)
    auth_type: Literal["key", "password"] | None = None
    secret: str | None = Field(default=None, min_length=1)
    passphrase: str | None = None
    host_key_fingerprint: str | None = None
    host_key_policy: Literal["tofu", "strict"] | None = None


class ServerResponse(BaseModel):
    id: str
    name: str
    hostname: str
    port: int
    username: str
    auth_type: str
    host_key_fingerprint: str | None
    host_key_policy: str
    os_name: str | None
    os_version: str | None
    is_supported_os: bool
    status: str
    last_seen_at: datetime | None
    metadata: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class ServerConnectResponse(BaseModel):
    server: ServerResponse
    connected: bool
    pinned_fingerprint: str | None
    message: str
