import pytest
from httpx import AsyncClient

from app.core.database import Base
from app.models import __all__ as all_models


def test_all_16_database_tables_registered() -> None:
    expected_tables = {
        "users",
        "sessions",
        "servers",
        "server_credentials",
        "ai_providers",
        "ai_models",
        "conversations",
        "messages",
        "agent_tasks",
        "agent_steps",
        "approvals",
        "server_memory",
        "server_snapshots",
        "terminal_sessions",
        "file_operations",
        "audit_logs",
    }
    assert len(all_models) == 16
    assert expected_tables.issubset(set(Base.metadata.tables.keys()))


@pytest.mark.asyncio
async def test_health_endpoint_reports_ok(client: AsyncClient) -> None:
    response = await client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data == {
        "status": "ok",
        "service": "ai-ssh-agent",
        "database": "ok",
        "redis": "ok",
    }
