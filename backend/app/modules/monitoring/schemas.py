from datetime import datetime
from typing import Any

from pydantic import BaseModel


class ServerSnapshotResponse(BaseModel):
    id: str
    server_id: str
    cpu_percent: float | None
    ram_used_mb: int | None
    ram_total_mb: int | None
    swap_used_mb: int | None
    swap_total_mb: int | None
    disk_used_gb: float | None
    disk_total_gb: float | None
    net_rx_bytes: int | None
    net_tx_bytes: int | None
    load_1m: float | None
    load_5m: float | None
    load_15m: float | None
    uptime_seconds: int | None
    status: str
    raw_summary: dict[str, Any]
    collected_at: datetime

    model_config = {"from_attributes": True}
