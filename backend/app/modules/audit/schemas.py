from datetime import datetime
from typing import Any

from pydantic import BaseModel


class AuditLogResponse(BaseModel):
    id: str
    user_id: str | None
    server_id: str | None
    operation: str
    tool_name: str | None
    sanitized_args: dict[str, Any]
    risk_level: int
    approval_id: str | None
    status: str
    duration_ms: int | None
    error_details: str | None
    ip_address: str | None
    created_at: datetime

    model_config = {"from_attributes": True}
