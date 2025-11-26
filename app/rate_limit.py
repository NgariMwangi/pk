from fastapi import HTTPException, status, Request, Depends
import redis.asyncio as redis

from .config import get_settings
from .redis_client import redis_dependency

# Pull settings once so we do not hit the environment repeatedly.
settings = get_settings()


def _rate_limit_key(ip: str) -> str:
    """Namespace helper for Redis keys tracking client IP counts."""
    # Example: rate:ip:127.0.0.1
    return f"rate:ip:{ip}"


async def rate_limiter(
    request: Request,
    client: redis.Redis = Depends(redis_dependency),
) -> None:
    """Guard endpoint access by tracking per-IP request counts in Redis."""
    # Derive IP of the caller; fallback keeps limiter functional during tests.
    client_ip = request.client.host if request.client else "unknown"
    # Compose the Redis key that stores that IP's counter.
    key = _rate_limit_key(client_ip)

    # Use a pipeline so INCR and EXPIRE happen atomically.
    async with client.pipeline() as pipe:
        try:
            # Increment the number of hits for this IP.
            pipe.incr(key, 1)
            # Set an expiry only when the key is new (nx=True prevents reset).
            pipe.expire(key, settings.rate_limit_window_seconds, nx=True)
            # Execute and capture results; first entry is the incremented value.
            current_count, _ = await pipe.execute()
        except redis.RedisError:
            # If Redis is unavailable, we prefer availability over strict limits.
            return

    # If the count breaches our configured cap, stop the request.
    if current_count and int(current_count) > settings.rate_limit:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Try again later.",
        )


