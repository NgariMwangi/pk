from typing import List, Optional
from fastapi import Depends, FastAPI, HTTPException, Query, status, Request
from sqlalchemy.orm import Session
import redis.asyncio as redis

from . import crud, models, schemas
from .cache import cache_note, get_cached_note, invalidate_note_cache
from .config import get_settings
from .database import Base, engine, get_db
from .rate_limit import rate_limiter
from .recent import get_recent_notes, push_recent_note
from .redis_client import redis_dependency

settings = get_settings()
app = FastAPI(title="Notes API", version="1.0.0")

Base.metadata.create_all(bind=engine)


@app.post("/notes", response_model=schemas.Note, status_code=status.HTTP_201_CREATED, dependencies=[Depends(rate_limiter)])
async def create_note(
    note_in: schemas.NoteCreate,
    db: Session = Depends(get_db),
    cache_client: redis.Redis = Depends(redis_dependency),
) -> schemas.Note:
    """Create a new note, persist it, and warm the cache."""
    # Write the note through the CRUD layer.
    note = crud.create_note(db, note_in)
    # Convert ORM object to Pydantic schema for consistent response format.
    note_schema = schemas.Note.model_validate(note)
    # Populate the cache so subsequent reads can be served from Redis.
    await _safe_cache_note(cache_client, note_schema)
    return note_schema


@app.get("/notes", response_model=schemas.NotesListResponse, dependencies=[Depends(rate_limiter)])
async def list_notes(
    tag: Optional[str] = Query(default=None),
    title_contains: Optional[str] = Query(default=None),
    include_deleted: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> schemas.NotesListResponse:
    """Return paginated metadata (count + items) for stored notes."""
    # Fetch notes from the database applying optional filters.
    notes = crud.list_notes(db, tag=tag, title_contains=title_contains, include_deleted=include_deleted)
    # Convert ORM models to API-friendly schemas.
    items = [schemas.Note.model_validate(note) for note in notes]
    # Respond with both count and items for easy pagination on the client.
    return schemas.NotesListResponse(total=len(items), items=items)


@app.get("/notes/recent", response_model=List[schemas.Note], dependencies=[Depends(rate_limiter)])
async def recent_notes(
    request: Request,
    db: Session = Depends(get_db),
    cache_client: redis.Redis = Depends(redis_dependency),
) -> List[schemas.Note]:
    """Return most recently viewed notes for the calling client."""
    # Pull the ordered list of note ids from Redis.
    note_ids = await _safe_get_recent(cache_client, request)
    items: List[schemas.Note] = []
    for note_id in note_ids:
        # Ensure each id still maps to a note in the primary store.
        note = crud.get_note(db, note_id, include_deleted=False)
        if note:
            items.append(schemas.Note.model_validate(note))
    return items


@app.get("/notes/{note_id}", response_model=schemas.Note, dependencies=[Depends(rate_limiter)])
async def read_note(
    note_id: int,
    request: Request,
    db: Session = Depends(get_db),
    cache_client: redis.Redis = Depends(redis_dependency),
    use_cache: bool = Query(default=True),
    include_deleted: bool = Query(default=False),
) -> schemas.Note:
    """Fetch a single note, honoring cache and soft-delete filters."""
    if use_cache:
        # Try serving from Redis first.
        note_schema = await _safe_get_cached_note(cache_client, note_id)
        if note_schema:
            # Successful cache hit still updates the recent list.
            await _safe_push_recent(cache_client, request, note_id)
            return note_schema

    # Cache disabled or miss: hit the database.
    note = crud.get_note(db, note_id, include_deleted=include_deleted)
    if not note:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Note not found")

    # Convert for response and repopulate cache for next time.
    note_schema = schemas.Note.model_validate(note)
    await _safe_cache_note(cache_client, note_schema)
    await _safe_push_recent(cache_client, request, note_id)
    return note_schema


@app.delete("/notes/{note_id}", response_model=schemas.Note, dependencies=[Depends(rate_limiter)])
async def delete_note(
    note_id: int,
    db: Session = Depends(get_db),
    cache_client: redis.Redis = Depends(redis_dependency),
) -> schemas.Note:
    """Soft delete a note and clear any cached copies."""
    # Include deleted rows so we can detect double-delete attempts.
    note = crud.get_note(db, note_id, include_deleted=True)
    if not note or note.is_deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Note not found")

    # Flip soft-delete flags.
    note = crud.soft_delete_note(db, note)
    note_schema = schemas.Note.model_validate(note)
    await _safe_invalidate_cache(cache_client, note_id)
    return note_schema


async def _safe_cache_note(client: redis.Redis, note: schemas.Note) -> None:
    """Best-effort cache write that tolerates Redis outages."""
    if not client:
        return
    try:
        await cache_note(client, note)
    except redis.RedisError:
        pass


async def _safe_get_cached_note(client: redis.Redis, note_id: int) -> Optional[schemas.Note]:
    """Fetch a note from cache, swallowing Redis failures."""
    if not client:
        return None
    try:
        return await get_cached_note(client, note_id)
    except redis.RedisError:
        return None


async def _safe_invalidate_cache(client: redis.Redis, note_id: int) -> None:
    """Remove a cached note without breaking if Redis is down."""
    if not client:
        return
    try:
        await invalidate_note_cache(client, note_id)
    except redis.RedisError:
        pass


async def _safe_push_recent(client: redis.Redis, request: Request, note_id: int) -> None:
    """Update per-client recent list but stay silent on Redis errors."""
    if not client:
        return
    if not request.client:
        return
    try:
        await push_recent_note(client, request.client.host, note_id)
    except redis.RedisError:
        pass


async def _safe_get_recent(client: redis.Redis, request: Request) -> List[int]:
    """Return recent ids for current client, or empty list on failure."""
    if not client or not request.client:
        return []
    try:
        return await get_recent_notes(client, request.client.host)
    except redis.RedisError:
        return []


