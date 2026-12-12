from datetime import datetime

from pydantic import BaseModel, Field


class TerminalCreateRequest(BaseModel):
    server_id: str
    cols: int = Field(default=120, ge=20, le=500)
    rows: int = Field(default=32, ge=5, le=200)


class TerminalSessionResponse(BaseModel):
    id: str
    server_id: str
    cols: int
    rows: int
    status: str
    started_at: datetime
    closed_at: datetime | None

    model_config = {"from_attributes": True}
