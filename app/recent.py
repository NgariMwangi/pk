from typing import List
import redis.asyncio as redis

from .config import get_settings

settings = get_settings()


def _recent_key(ip: str) -> str:
    return f"recent:ip:{ip}"


async def push_recent_note(client: redis.Redis, ip: str, note_id: int) -> None:
    """Record a note view per client IP while keeping list size bounded."""
    key = _recent_key(ip)
    async with client.pipeline() as pipe:
        pipe.lrem(key, 0, note_id)  # Avoid duplicate entries by removing old ones.
        pipe.lpush(key, note_id)  # Push the newest view to the head of the list.
        pipe.ltrim(key, 0, settings.recent_notes_limit - 1)  # Enforce list length.
        pipe.expire(key, settings.rate_limit_window_seconds)  # Auto-expire stale recents.
        await pipe.execute()


async def get_recent_notes(client: redis.Redis, ip: str) -> List[int]:
    """Return recently viewed note ids for the supplied client IP."""
    key = _recent_key(ip)
    values = await client.lrange(key, 0, settings.recent_notes_limit - 1)
    return [int(v) for v in values]


