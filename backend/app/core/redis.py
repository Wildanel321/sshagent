import redis.asyncio as aioredis


class RedisManager:
    """Manages async Redis client lifecycle and health verification."""

    def __init__(self, redis_url: str) -> None:
        self._redis_url = redis_url
        self._client: aioredis.Redis | None = None

    @property
    def client(self) -> aioredis.Redis:
        if self._client is None:
            self._client = aioredis.from_url(self._redis_url, decode_responses=True)
        return self._client

    def set_client(self, client: aioredis.Redis) -> None:
        """Allow dependency override in automated tests."""
        self._client = client

    async def ping(self) -> bool:
        try:
            result = await self.client.ping()
            return bool(result)
        except Exception:
            return False

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None
