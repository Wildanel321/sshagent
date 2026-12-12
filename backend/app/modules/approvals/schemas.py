from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class ApprovalDecisionRequest(BaseModel):
    decision: Literal["approved", "rejected"]


class ApprovalResponse(BaseModel):
    id: str
    task_id: str | None
    step_id: str | None
    user_id: str
    server_id: str
    tool_name: str
    canonical_args_json: str
    action_hash: str
    risk_level: int
    reason: str
    expected_impact: str
    status: str
    expires_at: datetime
    decided_by: str | None
    decided_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}
