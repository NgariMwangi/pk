import json
from typing import Any, Optional
import redis.asyncio as redis

from .config import get_settings
from .schemas import Note

# Load TTL and other settings once.
settings = get_settings()


def _note_cache_key(note_id: int) -> str:
    """Build a deterministic Redis key for storing note payloads."""
    return f"note:{note_id}"


async def get_cached_note(client: redis.Redis, note_id: int) -> Optional[Note]:
    """Return a cached note if available, otherwise None."""
    # Attempt to fetch the raw JSON blob from Redis.
    data = await client.get(_note_cache_key(note_id))
    if not data:
        return None
    # Deserialize JSON back to a python dict.
    payload: dict[str, Any] = json.loads(data)
    # Rehydrate into a Pydantic Note for consistent typing.
    return Note(**payload)


async def cache_note(client: redis.Redis, note: Note) -> None:
    """Serialize and store a note in Redis with a TTL."""
    await client.set(
        _note_cache_key(note.id),
        # Serialize via Pydantic so field aliases stay consistent.
        note.model_dump_json(),
        # TTL ensures stale cache eventually refreshes.
        ex=settings.note_cache_ttl_seconds,
    )


async def invalidate_note_cache(client: redis.Redis, note_id: int) -> None:
    """Remove a cached note after destructive operations."""
    await client.delete(_note_cache_key(note_id))


