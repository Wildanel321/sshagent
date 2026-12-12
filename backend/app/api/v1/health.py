from fastapi import APIRouter, Request
from pydantic import BaseModel
from sqlalchemy import text

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: str
    service: str
    database: str
    redis: str


@router.get("/health", response_model=HealthResponse)
async def health_check(request: Request) -> HealthResponse:
    container = request.app.state.container
    db_status = "ok"
    try:
        async with container.session_factory() as session:
            await session.execute(text("SELECT 1"))
    except Exception:
        db_status = "unavailable"

    redis_ok = await container.redis.ping()
    redis_status = "ok" if redis_ok else "unavailable"

    overall = "ok" if db_status == "ok" and redis_status == "ok" else "degraded"
    return HealthResponse(
        status=overall,
        service="ai-ssh-agent",
        database=db_status,
        redis=redis_status,
    )
