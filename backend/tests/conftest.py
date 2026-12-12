import base64
import os
from collections.abc import AsyncIterator

import fakeredis.aioredis
import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings
from app.core.database import Base
from app.main import create_app


@pytest.fixture
def test_settings() -> Settings:
    master_key = base64.urlsafe_b64encode(os.urandom(32)).decode("ascii")
    return Settings(
        app_env="test",
        database_url="sqlite+aiosqlite:///:memory:",
        redis_url="redis://localhost:6379/15",
        jwt_secret_key="test-jwt-secret-key-for-unit-tests-only-64-bytes-minimum",
        credential_master_key=master_key,
    )


@pytest.fixture
async def client(test_settings: Settings) -> AsyncIterator[AsyncClient]:
    app = create_app(test_settings)
    async with app.router.lifespan_context(app):
        container = app.state.container
        container.redis.set_client(fakeredis.aioredis.FakeRedis(decode_responses=True))
        async with container.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
            yield ac
