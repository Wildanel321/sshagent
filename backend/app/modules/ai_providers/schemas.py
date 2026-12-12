from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

ProviderType = Literal[
    "openai",
    "anthropic",
    "deepseek",
    "gemini",
    "openai_compatible",
    "local",
]


class AIModelCreateRequest(BaseModel):
    model_id: str = Field(min_length=1, max_length=160)
    display_name: str = Field(min_length=1, max_length=160)
    context_window: int = Field(default=128000, ge=1024, le=2_000_000)
    supports_tools: bool = True
    supports_streaming: bool = True
    is_default: bool = False


class AIModelResponse(BaseModel):
    id: str
    provider_id: str
    model_id: str
    display_name: str
    context_window: int
    supports_tools: bool
    supports_streaming: bool
    is_default: bool
    is_enabled: bool

    model_config = {"from_attributes": True}


class AIProviderCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    provider_type: ProviderType
    base_url: str | None = None
    api_key: str | None = None
    is_default: bool = False
    is_enabled: bool = True
    timeout_seconds: int = Field(default=60, ge=5, le=300)
    max_retries: int = Field(default=2, ge=0, le=5)


class AIProviderUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    base_url: str | None = None
    api_key: str | None = None
    is_default: bool | None = None
    is_enabled: bool | None = None
    timeout_seconds: int | None = Field(default=None, ge=5, le=300)
    max_retries: int | None = Field(default=None, ge=0, le=5)


class AIProviderResponse(BaseModel):
    id: str
    name: str
    provider_type: str
    base_url: str | None
    has_api_key: bool
    is_default: bool
    is_enabled: bool
    timeout_seconds: int
    max_retries: int
    health_status: str
    last_checked_at: datetime | None
    models: list[AIModelResponse]
    created_at: datetime


class AIProviderTestResponse(BaseModel):
    healthy: bool
    health_status: str
    message: str
    capabilities: dict[str, bool]
