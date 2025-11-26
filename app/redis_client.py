import asyncio
from typing import AsyncGenerator
import redis.asyncio as redis

from .config import get_settings

# Load configuration once at import time.
settings = get_settings()
# Single shared Redis client instance (lazy initialized).
_redis_instance: redis.Redis | None = None
# Async lock ensures only one task initializes the client.
_lock = asyncio.Lock()


async def get_redis() -> redis.Redis:
    """Create (once) and return an async Redis client."""
    global _redis_instance
    # Initialize the connection the first time this function is called.
    if _redis_instance is None:
        async with _lock:
            # Double-checked locking to avoid recreating the client.
            if _redis_instance is None:
                _redis_instance = redis.from_url(settings.redis_url)
    return _redis_instance


async def redis_dependency() -> AsyncGenerator[redis.Redis, None]:
    """FastAPI dependency that yields the shared Redis client."""
    # Await the singleton client.
    client = await get_redis()
    # Yield to FastAPI so routes receive the same connection.
    yield client


