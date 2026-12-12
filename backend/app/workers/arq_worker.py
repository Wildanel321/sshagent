"""ARQ background worker for periodic server monitoring and async agent tasks."""

import logging
from typing import Any

from arq.connections import RedisSettings

from app.core.config import get_settings

logger = logging.getLogger(__name__)


async def ping_worker(_ctx: dict[str, Any]) -> str:
    logger.info("Worker heartbeat executed.")
    return "pong"


async def startup(ctx: dict[str, Any]) -> None:
    ctx["settings"] = get_settings()
    logger.info("ARQ worker started.")


async def shutdown(_ctx: dict[str, Any]) -> None:
    logger.info("ARQ worker shutting down.")


class WorkerSettings:
    functions = [ping_worker]
    on_startup = startup
    on_shutdown = shutdown
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
