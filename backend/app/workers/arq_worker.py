"""ARQ background worker for periodic server monitoring and async agent tasks."""

import logging
from typing import Any

from arq import cron
from arq.connections import RedisSettings
from sqlalchemy import select

from app.core.config import get_settings
from app.core.dependencies import ServiceContainer
from app.models.server import Server
from app.modules.monitoring.service import MonitoringService
from app.modules.servers.service import ServerService

logger = logging.getLogger(__name__)


async def poll_server_metrics(ctx: dict[str, Any], user_id: str, server_id: str) -> str:
    container: ServiceContainer = ctx["container"]
    srv_svc = ServerService(
        settings=container.settings,
        cipher=container.cipher,
        ssh_manager=container.ssh_manager,
    )
    mon_svc = MonitoringService(
        ssh_manager=container.ssh_manager,
        server_service=srv_svc,
        broker=container.monitoring_broker,
    )
    async with container.session_factory() as db:
        snap = await mon_svc.collect_snapshot(db, user_id, server_id)
        return snap.status


async def poll_all_online_servers(ctx: dict[str, Any]) -> int:
    container: ServiceContainer = ctx["container"]
    count = 0
    async with container.session_factory() as db:
        servers = (await db.scalars(select(Server).where(Server.status == "online"))).all()
        targets = [(s.user_id, s.id) for s in servers]
    for user_id, server_id in targets:
        try:
            await poll_server_metrics(ctx, user_id, server_id)
            count += 1
        except Exception as exc:
            logger.warning("Scheduled monitoring failed for server %s: %s", server_id, exc)
    return count


async def startup(ctx: dict[str, Any]) -> None:
    settings = get_settings()
    ctx["settings"] = settings
    ctx["container"] = ServiceContainer(settings)
    logger.info("ARQ worker started.")


async def shutdown(ctx: dict[str, Any]) -> None:
    container: ServiceContainer | None = ctx.get("container")
    if container is not None:
        await container.shutdown()
    logger.info("ARQ worker shutting down.")


class WorkerSettings:
    functions = [poll_server_metrics]
    cron_jobs = [cron(poll_all_online_servers, minute=set(range(60)), second={0, 30})]
    on_startup = startup
    on_shutdown = shutdown
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
