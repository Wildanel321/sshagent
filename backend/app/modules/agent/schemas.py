from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class ConversationCreateRequest(BaseModel):
    server_id: str | None = None
    provider_id: str | None = None
    model_id: str | None = None
    title: str = Field(default="Server Operations Session", min_length=1, max_length=200)


class MessageResponse(BaseModel):
    id: str
    conversation_id: str
    role: str
    content: str
    tool_calls: Any = None
    token_usage: dict[str, Any] | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class ConversationResponse(BaseModel):
    id: str
    server_id: str | None
    provider_id: str | None
    model_id: str | None
    title: str
    created_at: datetime
    updated_at: datetime
    messages: list[MessageResponse] = []

    model_config = {"from_attributes": True}


class AgentTaskCreateRequest(BaseModel):
    server_id: str
    goal: str = Field(min_length=2, max_length=4000)
    conversation_id: str | None = None
    provider_id: str | None = None
    model_id: str | None = None
    max_tool_calls: int | None = Field(default=None, ge=1, le=50)


class AgentTaskResumeRequest(BaseModel):
    approval_id: str


class AgentStepResponse(BaseModel):
    id: str
    task_id: str
    step_index: int
    title: str
    tool_name: str
    sanitized_args: dict[str, Any]
    risk_level: int
    status: str
    output_summary: str | None
    error_message: str | None
    duration_ms: int | None
    created_at: datetime
    completed_at: datetime | None

    model_config = {"from_attributes": True}


class AgentTaskResponse(BaseModel):
    id: str
    server_id: str
    conversation_id: str | None
    goal: str
    state: str
    plan: Any = None
    summary: str | None
    error_message: str | None
    tool_calls_count: int
    max_tool_calls: int
    started_at: datetime | None
    completed_at: datetime | None
    cancelled_at: datetime | None
    created_at: datetime
    steps: list[AgentStepResponse] = []

    model_config = {"from_attributes": True}
