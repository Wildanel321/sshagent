"""Dependency injection container and FastAPI dependency providers."""

from collections.abc import AsyncGenerator
from typing import cast

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.database import create_engine_and_sessionmaker
from app.core.redis import RedisManager
from app.core.security import AESGCMCredentialCipher, CredentialCipher
from app.modules.agent.orchestrator import AgentEventBroker
from app.modules.monitoring.service import MonitoringBroker
from app.modules.ssh.pool import SSHConnectionManager


class ServiceContainer:
    """Explicit DI container holding singleton infrastructure adapters."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.engine: AsyncEngine
        self.session_factory: async_sessionmaker[AsyncSession]
        self.engine, self.session_factory = create_engine_and_sessionmaker(
            database_url=settings.database_url,
            echo=settings.db_echo,
            pool_size=settings.db_pool_size,
            max_overflow=settings.db_max_overflow,
        )
        self.redis = RedisManager(settings.redis_url)
        self.cipher: CredentialCipher = AESGCMCredentialCipher(settings.credential_master_key)
        self.ssh_manager = SSHConnectionManager()
        self.agent_broker = AgentEventBroker()
        self.monitoring_broker = MonitoringBroker()

    async def shutdown(self) -> None:
        await self.ssh_manager.close_all()
        await self.redis.close()
        await self.engine.dispose()


def get_container(request: Request) -> ServiceContainer:
    return cast(ServiceContainer, request.app.state.container)


async def get_db(request: Request) -> AsyncGenerator[AsyncSession, None]:
    container: ServiceContainer = request.app.state.container
    async with container.session_factory() as session:
        yield session
