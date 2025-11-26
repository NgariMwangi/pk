# Code Walkthrough - Notes API

This document provides a detailed line-by-line explanation of the Notes API codebase for presentation purposes.

---

## Table of Contents

1. [app/config.py - Configuration Management](#appconfigpy---configuration-management)
2. [app/database.py - Database Setup](#appdatabasepy---database-setup)
3. [app/models.py - Database Models](#appmodelspy---database-models)
4. [app/schemas.py - Pydantic Validation Models](#appschemaspy---pydantic-validation-models)
5. [app/redis_client.py - Redis Connection Management](#appredis_clientpy---redis-connection-management)
6. [app/crud.py - Database Operations](#appcrudpy---database-operations)
7. [app/cache.py - Redis Caching](#appcachepy---redis-caching)
8. [app/rate_limit.py - Rate Limiting](#apprate_limitpy---rate-limiting)
9. [app/recent.py - Recently Viewed Notes](#apprecentpy---recently-viewed-notes)
10. [app/main.py - FastAPI Application](#appmainpy---fastapi-application)

---

## app/config.py - Configuration Management

This file handles all application configuration using Pydantic Settings.

```python
from functools import lru_cache
```
**Line 1:** Imports `lru_cache` decorator from `functools`. This will cache the settings function to avoid reading environment variables multiple times.

```python
from pydantic import Field
```
**Line 2:** Imports `Field` from Pydantic to define field constraints and metadata.

```python
from pydantic_settings import BaseSettings, SettingsConfigDict
```
**Line 3:** Imports Pydantic v2 settings classes. `BaseSettings` is the base class for settings, and `SettingsConfigDict` is used for configuration.

```python
class Settings(BaseSettings):
```
**Line 6:** Defines a `Settings` class that inherits from `BaseSettings`. This class will automatically read from environment variables and `.env` files.

```python
    model_config = SettingsConfigDict(
```
**Line 7:** Sets up the Pydantic v2 model configuration using `SettingsConfigDict`.

```python
        env_file=".env",
```
**Line 8:** Specifies that settings should be loaded from a `.env` file if it exists.

```python
        populate_by_name=True,
```
**Line 9:** Allows settings to be accessed by both field name and alias (e.g., `database_url` or `DATABASE_URL`).

```python
    database_url: str = Field(default="sqlite:///./notes.db", alias="DATABASE_URL")
```
**Line 12:** Defines the database URL setting with a default SQLite path. The `alias` allows it to be set via `DATABASE_URL` environment variable.

```python
    redis_url: str = Field(default="redis://localhost:6379/0", alias="REDIS_URL")
```
**Line 13:** Defines Redis connection URL with default localhost connection. Database 0 is used by default.

```python
    rate_limit: int = Field(default=100, alias="RATE_LIMIT")
```
**Line 14:** Maximum number of requests allowed per time window (default: 100).

```python
    rate_limit_window_seconds: int = Field(default=600, alias="RATE_LIMIT_WINDOW")
```
**Line 15:** Time window for rate limiting in seconds (default: 600 = 10 minutes).

```python
    note_cache_ttl_seconds: int = Field(default=300, alias="NOTE_CACHE_TTL")
```
**Line 16:** Time-to-live for cached notes in seconds (default: 300 = 5 minutes).

```python
    recent_notes_limit: int = Field(default=5, alias="RECENT_NOTES_LIMIT")
```
**Line 17:** Maximum number of recently viewed notes to track per client (default: 5).

```python
@lru_cache
```
**Line 20:** Decorator that caches the result of `get_settings()` function. This ensures settings are only loaded once and reused.

```python
def get_settings() -> Settings:
```
**Line 21:** Function that returns a `Settings` instance. The `@lru_cache` ensures it's only instantiated once.

```python
    return Settings()
```
**Line 22:** Creates and returns a new `Settings` instance. Pydantic automatically reads from environment variables and `.env` file.

---

## app/database.py - Database Setup

This file sets up the SQLAlchemy database connection and session management.

```python
from sqlalchemy import create_engine
```
**Line 1:** Imports `create_engine` to create database connection engines.

```python
from sqlalchemy.orm import sessionmaker, declarative_base
```
**Line 2:** Imports `sessionmaker` for creating database sessions and `declarative_base` for ORM model base class.

```python
from .config import get_settings
```
**Line 4:** Imports the settings function to get database configuration.

```python
settings = get_settings()
```
**Line 6:** Gets the application settings instance.

```python
engine = create_engine(settings.database_url, connect_args={"check_same_thread": False} if "sqlite" in settings.database_url else {})
```
**Line 8:** Creates the database engine. For SQLite, `check_same_thread=False` is needed because SQLite by default doesn't allow connections from different threads. For other databases, no special connection args are needed.

```python
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
```
**Line 9:** Creates a session factory. `autocommit=False` means transactions must be explicitly committed. `autoflush=False` means changes aren't automatically flushed to the database. `bind=engine` connects it to our database engine.

```python
Base = declarative_base()
```
**Line 10:** Creates the base class that all ORM models will inherit from. This provides the table mapping functionality.

```python
def get_db():
```
**Line 13:** Defines a generator function that yields database sessions. This is used as a FastAPI dependency.

```python
    db = SessionLocal()
```
**Line 14:** Creates a new database session from the session factory.

```python
    try:
```
**Line 15:** Starts a try block to ensure the session is always closed.

```python
        yield db
```
**Line 16:** Yields the session to the route handler. FastAPI will inject this as a dependency.

```python
    finally:
```
**Line 17:** Ensures cleanup code runs even if an error occurs.

```python
        db.close()
```
**Line 18:** Closes the database session, releasing the connection back to the pool.

---

## app/models.py - Database Models

This file defines the SQLAlchemy ORM model for the Note table.

```python
import datetime as dt
```
**Line 1:** Imports datetime module with alias `dt` for timestamp fields.

```python
from sqlalchemy import Column, DateTime, Integer, String, Text, Boolean
```
**Line 2:** Imports SQLAlchemy column types and the `Column` class for defining table columns.

```python
from sqlalchemy.dialects.sqlite import JSON as SQLiteJSON
```
**Line 3:** Imports SQLite-specific JSON type (for older SQLite versions that don't have native JSON).

```python
from sqlalchemy.dialects.postgresql import JSONB
```
**Line 4:** Imports PostgreSQL's JSONB type for efficient JSON storage.

```python
from sqlalchemy.types import JSON
```
**Line 5:** Imports the generic JSON type.

```python
from .database import Base
```
**Line 7:** Imports the declarative base class.

```python
JsonType = JSON().with_variant(SQLiteJSON(), "sqlite").with_variant(JSONB(), "postgresql")
```
**Line 10:** Creates a JSON type that adapts to the database being used. For SQLite, it uses `SQLiteJSON`, for PostgreSQL it uses `JSONB`, and for others it uses the generic `JSON`.

```python
class Note(Base):
```
**Line 13:** Defines the `Note` class inheriting from `Base`. This makes it a SQLAlchemy ORM model.

```python
    __tablename__ = "notes"
```
**Line 14:** Specifies the database table name as "notes".

```python
    id = Column(Integer, primary_key=True, index=True)
```
**Line 16:** Defines the `id` column as an integer, primary key, and indexed for fast lookups.

```python
    title = Column(String(100), nullable=False)
```
**Line 17:** Defines `title` as a string with max length 100 characters. `nullable=False` means it's required.

```python
    content = Column(Text, nullable=False)
```
**Line 18:** Defines `content` as a text field (unlimited length). Also required.

```python
    tags = Column(JsonType, nullable=True, default=list)
```
**Line 19:** Defines `tags` as a JSON field that can store a list. It's optional (`nullable=True`) and defaults to an empty list.

```python
    created_at = Column(DateTime, default=dt.datetime.utcnow, nullable=False)
```
**Line 20:** Defines `created_at` timestamp. `default=dt.datetime.utcnow` automatically sets the current UTC time when a note is created.

```python
    updated_at = Column(DateTime, default=dt.datetime.utcnow, onupdate=dt.datetime.utcnow, nullable=False)
```
**Line 21:** Defines `updated_at` timestamp. `onupdate=dt.datetime.utcnow` automatically updates it whenever the record is modified.

```python
    is_deleted = Column(Boolean, default=False, nullable=False)
```
**Line 22:** Defines `is_deleted` flag for soft delete functionality. Defaults to `False`.

```python
    deleted_at = Column(DateTime, nullable=True)
```
**Line 23:** Defines `deleted_at` timestamp to record when a note was soft-deleted. Optional field.

---

## app/schemas.py - Pydantic Validation Models

This file defines Pydantic models for request/response validation and serialization.

```python
from datetime import datetime
```
**Line 1:** Imports `datetime` for timestamp fields in response models.

```python
from typing import List, Optional
```
**Line 2:** Imports type hints for lists and optional values.

```python
from pydantic import BaseModel, Field, validator
```
**Line 3:** Imports Pydantic classes: `BaseModel` for models, `Field` for field constraints, and `validator` for custom validation.

```python
class NoteBase(BaseModel):
```
**Line 6:** Base class containing common fields shared by create and response models.

```python
    title: str = Field(..., min_length=1, max_length=100)
```
**Line 7:** Defines `title` as required (`...`), string type, with length constraints (1-100 characters).

```python
    content: str = Field(..., min_length=1, max_length=5000)
```
**Line 8:** Defines `content` as required string with length constraints (1-5000 characters).

```python
    tags: Optional[List[str]] = Field(default=None)
```
**Line 9:** Defines `tags` as an optional list of strings, defaulting to `None`.

```python
    @validator("tags")
```
**Line 11:** Decorator that marks this method as a validator for the `tags` field.

```python
    def validate_tags(cls, tags):
```
**Line 12:** Validator method. `cls` is the class, `tags` is the value being validated.

```python
        if tags is None:
```
**Line 13:** Checks if tags is None (which is allowed).

```python
            return tags
```
**Line 14:** Returns None if tags is None (no validation needed).

```python
        for tag in tags:
```
**Line 15:** Iterates through each tag in the list.

```python
            if not isinstance(tag, str) or not (0 < len(tag) <= 30):
```
**Line 16:** Validates each tag: must be a string and have length between 1 and 30 characters.

```python
                raise ValueError("Each tag must be a non-empty string up to 30 characters")
```
**Line 17:** Raises validation error if a tag doesn't meet requirements.

```python
        return tags
```
**Line 18:** Returns the validated tags list.

```python
class NoteCreate(NoteBase):
```
**Line 21:** Model for creating a note. Inherits all fields from `NoteBase`.

```python
    pass
```
**Line 22:** No additional fields needed; inherits everything from `NoteBase`.

```python
class NoteUpdate(BaseModel):
```
**Line 25:** Model for updating a note. All fields are optional since you might only update one field.

```python
    title: Optional[str] = Field(default=None, min_length=1, max_length=100)
```
**Line 26:** Optional title field with same constraints as create model.

```python
    content: Optional[str] = Field(default=None, min_length=1, max_length=5000)
```
**Line 27:** Optional content field with same constraints.

```python
    tags: Optional[List[str]] = Field(default=None)
```
**Line 28:** Optional tags field (validation handled by NoteBase if provided).

```python
class Note(NoteBase):
```
**Line 31:** Response model that includes all base fields plus database-generated fields.

```python
    id: int
```
**Line 32:** Note ID from database.

```python
    created_at: datetime
```
**Line 33:** Timestamp when note was created.

```python
    updated_at: datetime
```
**Line 34:** Timestamp when note was last updated.

```python
    is_deleted: bool
```
**Line 35:** Soft delete flag.

```python
    deleted_at: Optional[datetime] = None
```
**Line 36:** Timestamp when note was deleted (None if not deleted).

```python
    class Config:
```
**Line 38:** Pydantic configuration class (v1 style, still works in v2).

```python
        from_attributes = True
```
**Line 39:** Allows Pydantic to read from ORM model attributes (enables `model_validate()` to work with SQLAlchemy models).

```python
class NotesListResponse(BaseModel):
```
**Line 42:** Response model for the list notes endpoint.

```python
    total: int
```
**Line 43:** Total count of notes in the response.

```python
    items: List[Note]
```
**Line 44:** List of note objects.

```python
class RecentlyViewedResponse(BaseModel):
```
**Line 47:** Response model for recently viewed notes (currently unused but available).

```python
    items: List[Note]
```
**Line 48:** List of recently viewed note objects.

---

## app/redis_client.py - Redis Connection Management

This file manages the Redis connection using a singleton pattern.

```python
import asyncio
```
**Line 1:** Imports asyncio for async locks.

```python
from typing import AsyncGenerator
```
**Line 2:** Imports type hint for async generator functions.

```python
import redis.asyncio as redis
```
**Line 3:** Imports the async Redis client library.

```python
from .config import get_settings
```
**Line 5:** Imports settings to get Redis URL.

```python
settings = get_settings()
```
**Line 7:** Gets application settings.

```python
_redis_instance: redis.Redis | None = None
```
**Line 8:** Global variable to store the singleton Redis instance. Initialized as `None`.

```python
_lock = asyncio.Lock()
```
**Line 9:** Async lock to prevent race conditions when initializing the Redis connection.

```python
async def get_redis() -> redis.Redis:
```
**Line 12:** Async function that returns the Redis client instance (singleton pattern).

```python
    global _redis_instance
```
**Line 13:** Declares we're modifying the global variable.

```python
    if _redis_instance is None:
```
**Line 14:** Checks if Redis instance hasn't been created yet.

```python
        async with _lock:
```
**Line 15:** Acquires the lock to prevent multiple simultaneous initializations.

```python
            if _redis_instance is None:
```
**Line 16:** Double-check pattern: verify it's still None after acquiring lock (another coroutine might have created it).

```python
                _redis_instance = redis.from_url(settings.redis_url)
```
**Line 17:** Creates Redis client from URL string and stores it in the global variable.

```python
    return _redis_instance
```
**Line 18:** Returns the Redis instance (either newly created or existing).

```python
async def redis_dependency() -> AsyncGenerator[redis.Redis, None]:
```
**Line 21:** FastAPI dependency function that yields a Redis client. The `AsyncGenerator` type indicates it yields values and can be used as a dependency.

```python
    client = await get_redis()
```
**Line 22:** Gets the Redis client instance.

```python
    yield client
```
**Line 23:** Yields the client to the route handler. FastAPI will inject this.

---

## app/crud.py - Database Operations

This file contains all database CRUD (Create, Read, Update, Delete) operations.

```python
import datetime as dt
```
**Line 1:** Imports datetime for timestamp operations.

```python
from typing import Optional, Sequence
```
**Line 2:** Imports type hints: `Optional` for nullable values, `Sequence` for read-only sequences.

```python
from sqlalchemy import select
```
**Line 3:** Imports SQLAlchemy's `select` function for building queries (SQLAlchemy 2.0 style).

```python
from sqlalchemy.orm import Session
```
**Line 4:** Imports `Session` type for type hints.

```python
from . import models, schemas
```
**Line 6:** Imports database models and Pydantic schemas.

```python
def create_note(db: Session, note_in: schemas.NoteCreate) -> models.Note:
```
**Line 9:** Function to create a new note. Takes a database session and a Pydantic schema, returns a Note model.

```python
    note = models.Note(
```
**Line 10:** Creates a new Note ORM instance.

```python
        title=note_in.title,
```
**Line 11:** Sets the title from the input schema.

```python
        content=note_in.content,
```
**Line 12:** Sets the content from the input schema.

```python
        tags=note_in.tags or [],
```
**Line 13:** Sets tags from input, or empty list if None.

```python
    db.add(note)
```
**Line 15:** Adds the note to the session (stages it for insertion).

```python
    db.commit()
```
**Line 16:** Commits the transaction, actually inserting the note into the database.

```python
    db.refresh(note)
```
**Line 17:** Refreshes the note object from the database to get auto-generated fields like `id` and timestamps.

```python
    return note
```
**Line 18:** Returns the created note.

```python
def get_note(db: Session, note_id: int, include_deleted: bool = False) -> Optional[models.Note]:
```
**Line 21:** Function to retrieve a single note by ID. `include_deleted` controls whether to include soft-deleted notes.

```python
    stmt = select(models.Note).where(models.Note.id == note_id)
```
**Line 22:** Builds a SELECT query filtering by note ID.

```python
    if not include_deleted:
```
**Line 23:** Checks if we should exclude deleted notes.

```python
        stmt = stmt.where(models.Note.is_deleted.is_(False))
```
**Line 24:** Adds a filter to exclude deleted notes. `.is_(False)` is SQLAlchemy's way to check for False (not just falsy).

```python
    return db.scalar(stmt)
```
**Line 25:** Executes the query and returns a single scalar result (the Note object, or None if not found).

```python
def list_notes(
```
**Line 28:** Function to list notes with optional filtering.

```python
    db: Session,
```
**Line 29:** Database session parameter.

```python
    *,
```
**Line 30:** `*` forces all following parameters to be keyword-only (prevents positional arguments).

```python
    tag: Optional[str] = None,
```
**Line 31:** Optional tag filter.

```python
    title_contains: Optional[str] = None,
```
**Line 32:** Optional title search filter.

```python
    include_deleted: bool = False,
```
**Line 33:** Whether to include deleted notes.

```python
) -> Sequence[models.Note]:
```
**Line 34:** Returns a sequence of Note objects.

```python
    stmt = select(models.Note)
```
**Line 35:** Starts with a SELECT query for all notes.

```python
    if not include_deleted:
```
**Line 36:** Checks if we should exclude deleted notes.

```python
        stmt = stmt.where(models.Note.is_deleted.is_(False))
```
**Line 37:** Adds filter to exclude deleted notes.

```python
    if title_contains:
```
**Line 38:** Checks if title search filter is provided.

```python
        stmt = stmt.where(models.Note.title.ilike(f"%{title_contains}%"))
```
**Line 39:** Adds case-insensitive LIKE filter. `%` wildcards match any characters before/after the search term.

```python
    stmt = stmt.order_by(models.Note.created_at.desc())
```
**Line 40:** Orders results by creation date, newest first.

```python
    results = db.execute(stmt).scalars().all()
```
**Line 41:** Executes the query. `.scalars()` extracts the scalar values (Note objects), `.all()` gets all results.

```python
    if tag:
```
**Line 42:** Checks if tag filter is provided.

```python
        results = [note for note in results if note.tags and tag in note.tags]
```
**Line 43:** Filters results in Python (since tags is JSON, SQL filtering is complex). Keeps only notes that have the tag in their tags list.

```python
    return results
```
**Line 44:** Returns the filtered and sorted list of notes.

```python
def soft_delete_note(db: Session, note: models.Note) -> models.Note:
```
**Line 47:** Function to soft-delete a note (marks as deleted instead of removing).

```python
    note.is_deleted = True
```
**Line 48:** Sets the deleted flag to True.

```python
    note.deleted_at = dt.datetime.utcnow()
```
**Line 49:** Records the current UTC time as the deletion timestamp.

```python
    db.add(note)
```
**Line 50:** Adds the note to the session (marks it as modified).

```python
    db.commit()
```
**Line 51:** Commits the changes to the database.

```python
    db.refresh(note)
```
**Line 52:** Refreshes the note to ensure we have the latest data.

```python
    return note
```
**Line 53:** Returns the updated note.

---

## app/cache.py - Redis Caching

This file handles caching note objects in Redis.

```python
import json
```
**Line 1:** Imports JSON module for serialization.

```python
from typing import Any, Optional
```
**Line 2:** Imports type hints.

```python
import redis.asyncio as redis
```
**Line 3:** Imports async Redis client.

```python
from .config import get_settings
```
**Line 5:** Imports settings for cache TTL.

```python
from .schemas import Note
```
**Line 6:** Imports Note Pydantic schema.

```python
settings = get_settings()
```
**Line 8:** Gets application settings.

```python
def _note_cache_key(note_id: int) -> str:
```
**Line 11:** Helper function to generate Redis cache key for a note.

```python
    return f"note:{note_id}"
```
**Line 12:** Returns a string like "note:123" for note ID 123.

```python
async def get_cached_note(client: redis.Redis, note_id: int) -> Optional[Note]:
```
**Line 15:** Function to retrieve a note from cache.

```python
    data = await client.get(_note_cache_key(note_id))
```
**Line 16:** Gets the cached JSON string from Redis using the note ID key.

```python
    if not data:
```
**Line 17:** Checks if cache miss (key doesn't exist or expired).

```python
        return None
```
**Line 18:** Returns None if not cached.

```python
    payload: dict[str, Any] = json.loads(data)
```
**Line 19:** Parses the JSON string into a Python dictionary.

```python
    return Note(**payload)
```
**Line 20:** Creates a Pydantic Note object from the dictionary and returns it.

```python
async def cache_note(client: redis.Redis, note: Note) -> None:
```
**Line 23:** Function to store a note in cache.

```python
    await client.set(
```
**Line 24:** Sets a value in Redis.

```python
        _note_cache_key(note.id),
```
**Line 25:** Uses the note ID to generate the cache key.

```python
        note.model_dump_json(),
```
**Line 26:** Serializes the Pydantic note to JSON string.

```python
        ex=settings.note_cache_ttl_seconds,
```
**Line 27:** Sets expiration time in seconds (Time To Live).

```python
    )
```
**Line 28:** Closes the `set()` call.

```python
async def invalidate_note_cache(client: redis.Redis, note_id: int) -> None:
```
**Line 31:** Function to remove a note from cache (called when note is deleted).

```python
    await client.delete(_note_cache_key(note_id))
```
**Line 32:** Deletes the cache key from Redis, removing the cached note.

---

## app/rate_limit.py - Rate Limiting

This file implements rate limiting using Redis counters.

```python
from fastapi import HTTPException, status, Request, Depends
```
**Line 1:** Imports FastAPI classes: `HTTPException` for errors, `status` for HTTP status codes, `Request` to access request info, `Depends` for dependency injection.

```python
import redis.asyncio as redis
```
**Line 2:** Imports async Redis client.

```python
from .config import get_settings
```
**Line 4:** Imports settings for rate limit configuration.

```python
from .redis_client import redis_dependency
```
**Line 5:** Imports the Redis dependency function.

```python
settings = get_settings()
```
**Line 7:** Gets application settings.

```python
def _rate_limit_key(ip: str) -> str:
```
**Line 10:** Helper function to generate Redis key for rate limiting.

```python
    return f"rate:ip:{ip}"
```
**Line 11:** Returns a key like "rate:ip:127.0.0.1" for tracking requests per IP.

```python
async def rate_limiter(
```
**Line 14:** FastAPI dependency function that enforces rate limiting.

```python
    request: Request,
```
**Line 15:** FastAPI Request object to access client information.

```python
    client: redis.Redis = Depends(redis_dependency),
```
**Line 16:** Redis client injected via dependency injection.

```python
) -> None:
```
**Line 17:** Returns None (just enforces limit, doesn't return a value).

```python
    client_ip = request.client.host if request.client else "unknown"
```
**Line 18:** Extracts the client IP address from the request, or "unknown" if unavailable.

```python
    key = _rate_limit_key(client_ip)
```
**Line 19:** Generates the Redis key for this IP address.

```python
    async with client.pipeline() as pipe:
```
**Line 21:** Creates a Redis pipeline for atomic operations (multiple commands executed together).

```python
        try:
```
**Line 22:** Starts try block to handle Redis errors gracefully.

```python
            pipe.incr(key, 1)
```
**Line 23:** Adds increment command to pipeline: increases the counter by 1 (creates key with value 1 if it doesn't exist).

```python
            pipe.expire(key, settings.rate_limit_window_seconds, nx=True)
```
**Line 24:** Adds expire command: sets TTL on the key. `nx=True` means "only set expiration if key doesn't exist" (prevents resetting expiration on existing keys).

```python
            current_count, _ = await pipe.execute()
```
**Line 25:** Executes all pipeline commands atomically. Returns tuple of results: `(increment_result, expire_result)`. We only need the count.

```python
        except redis.RedisError:
```
**Line 26:** Catches any Redis-related errors.

```python
            # if Redis fails, skip throttling to favor availability.
```
**Line 27:** Comment explaining the fail-safe behavior.

```python
            return
```
**Line 28:** Returns without raising an error, allowing the request to proceed (graceful degradation).

```python
    if current_count and int(current_count) > settings.rate_limit:
```
**Line 30:** Checks if the request count exceeds the limit. `current_count` might be None if Redis failed, so we check it exists first.

```python
        raise HTTPException(
```
**Line 31:** Raises an HTTP exception to block the request.

```python
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
```
**Line 32:** Sets HTTP 429 status code (standard for rate limiting).

```python
            detail="Rate limit exceeded. Try again later.",
```
**Line 33:** Error message returned to the client.

```python
        )
```
**Line 34:** Closes the HTTPException constructor.

---

## app/recent.py - Recently Viewed Notes

This file manages the recently viewed notes feature using Redis lists.

```python
from typing import List
```
**Line 1:** Imports List type hint.

```python
import redis.asyncio as redis
```
**Line 2:** Imports async Redis client.

```python
from .config import get_settings
```
**Line 4:** Imports settings for recent notes limit.

```python
settings = get_settings()
```
**Line 6:** Gets application settings.

```python
def _recent_key(ip: str) -> str:
```
**Line 9:** Helper function to generate Redis key for recent notes.

```python
    return f"recent:ip:{ip}"
```
**Line 10:** Returns a key like "recent:ip:127.0.0.1" for storing recent notes per IP.

```python
async def push_recent_note(client: redis.Redis, ip: str, note_id: int) -> None:
```
**Line 13:** Function to add a note to the recent list for a client IP.

```python
    key = _recent_key(ip)
```
**Line 14:** Generates the Redis key for this IP.

```python
    async with client.pipeline() as pipe:
```
**Line 15:** Creates a Redis pipeline for atomic operations.

```python
        pipe.lrem(key, 0, note_id)
```
**Line 16:** Removes all occurrences of this note_id from the list (if it exists). `0` means remove all occurrences.

```python
        pipe.lpush(key, note_id)
```
**Line 17:** Pushes the note_id to the left (beginning) of the list, making it the most recent.

```python
        pipe.ltrim(key, 0, settings.recent_notes_limit - 1)
```
**Line 18:** Trims the list to keep only the first N items (removes old entries beyond the limit).

```python
        pipe.expire(key, settings.rate_limit_window_seconds)
```
**Line 19:** Sets expiration on the list (same as rate limit window, cleans up old data).

```python
        await pipe.execute()
```
**Line 20:** Executes all pipeline commands atomically.

```python
async def get_recent_notes(client: redis.Redis, ip: str) -> List[int]:
```
**Line 23:** Function to retrieve the list of recently viewed note IDs for a client IP.

```python
    key = _recent_key(ip)
```
**Line 24:** Generates the Redis key for this IP.

```python
    values = await client.lrange(key, 0, settings.recent_notes_limit - 1)
```
**Line 25:** Gets the list of note IDs from Redis. `lrange` returns elements from index 0 to N-1.

```python
    return [int(v) for v in values]
```
**Line 26:** Converts Redis string values to integers and returns the list.

---

## app/main.py - FastAPI Application

This is the main application file that defines all API endpoints.

```python
from typing import List, Optional
```
**Line 1:** Imports type hints for lists and optional values.

```python
from fastapi import Depends, FastAPI, HTTPException, Query, status, Request
```
**Line 2:** Imports FastAPI components: `Depends` for dependencies, `FastAPI` for the app, `HTTPException` for errors, `Query` for query parameters, `status` for HTTP codes, `Request` for request object.

```python
from sqlalchemy.orm import Session
```
**Line 3:** Imports SQLAlchemy Session type.

```python
import redis.asyncio as redis
```
**Line 4:** Imports async Redis client type.

```python
from . import crud, models, schemas
```
**Line 6:** Imports CRUD operations, database models, and Pydantic schemas.

```python
from .cache import cache_note, get_cached_note, invalidate_note_cache
```
**Line 7:** Imports cache utility functions.

```python
from .config import get_settings
```
**Line 8:** Imports settings function.

```python
from .database import Base, engine, get_db
```
**Line 9:** Imports database base class, engine, and session dependency.

```python
from .rate_limit import rate_limiter
```
**Line 10:** Imports the rate limiter dependency.

```python
from .recent import get_recent_notes, push_recent_note
```
**Line 11:** Imports recent notes functions.

```python
from .redis_client import redis_dependency
```
**Line 12:** Imports Redis dependency function.

```python
settings = get_settings()
```
**Line 14:** Gets application settings.

```python
app = FastAPI(title="Notes API", version="1.0.0")
```
**Line 15:** Creates the FastAPI application instance with title and version metadata.

```python
Base.metadata.create_all(bind=engine)
```
**Line 17:** Creates all database tables if they don't exist. This runs on application startup.

```python
@app.post("/notes", response_model=schemas.Note, status_code=status.HTTP_201_CREATED, dependencies=[Depends(rate_limiter)])
```
**Line 20:** Defines POST endpoint for creating notes. `response_model` specifies the response format, `status_code` sets HTTP 201, `dependencies` applies rate limiting.

```python
async def create_note(
```
**Line 21:** Async function handler for creating notes.

```python
    note_in: schemas.NoteCreate,
```
**Line 22:** Request body validated against `NoteCreate` schema.

```python
    db: Session = Depends(get_db),
```
**Line 23:** Database session injected via dependency.

```python
    cache_client: redis.Redis = Depends(redis_dependency),
```
**Line 24:** Redis client injected via dependency.

```python
) -> schemas.Note:
```
**Line 25:** Return type annotation.

```python
    note = crud.create_note(db, note_in)
```
**Line 26:** Creates the note in the database using CRUD function.

```python
    note_schema = schemas.Note.model_validate(note)
```
**Line 27:** Converts SQLAlchemy model to Pydantic schema for response.

```python
    await _safe_cache_note(cache_client, note_schema)
```
**Line 28:** Caches the note in Redis (safely handles Redis errors).

```python
    return note_schema
```
**Line 29:** Returns the created note.

```python
@app.get("/notes", response_model=schemas.NotesListResponse, dependencies=[Depends(rate_limiter)])
```
**Line 32:** Defines GET endpoint for listing notes. Returns `NotesListResponse` with total and items.

```python
async def list_notes(
```
**Line 33:** Async function handler.

```python
    tag: Optional[str] = Query(default=None),
```
**Line 34:** Optional query parameter for filtering by tag.

```python
    title_contains: Optional[str] = Query(default=None),
```
**Line 35:** Optional query parameter for searching title text.

```python
    include_deleted: bool = Query(default=False),
```
**Line 36:** Optional query parameter to include soft-deleted notes.

```python
    db: Session = Depends(get_db),
```
**Line 37:** Database session dependency.

```python
) -> schemas.NotesListResponse:
```
**Line 38:** Return type.

```python
    notes = crud.list_notes(db, tag=tag, title_contains=title_contains, include_deleted=include_deleted)
```
**Line 39:** Retrieves notes from database with filters applied.

```python
    items = [schemas.Note.model_validate(note) for note in notes]
```
**Line 40:** Converts each database model to Pydantic schema using list comprehension.

```python
    return schemas.NotesListResponse(total=len(items), items=items)
```
**Line 41:** Returns response with total count and note list.

```python
@app.get("/notes/recent", response_model=List[schemas.Note], dependencies=[Depends(rate_limiter)])
```
**Line 44:** Defines GET endpoint for recently viewed notes. Must be defined before `/notes/{note_id}` to avoid route conflicts.

```python
async def recent_notes(
```
**Line 45:** Async function handler.

```python
    request: Request,
```
**Line 46:** Request object to access client IP.

```python
    db: Session = Depends(get_db),
```
**Line 47:** Database session.

```python
    cache_client: redis.Redis = Depends(redis_dependency),
```
**Line 48:** Redis client.

```python
) -> List[schemas.Note]:
```
**Line 49:** Returns list of notes.

```python
    note_ids = await _safe_get_recent(cache_client, request)
```
**Line 50:** Gets list of recently viewed note IDs from Redis for this client IP.

```python
    items: List[schemas.Note] = []
```
**Line 51:** Initializes empty list for results.

```python
    for note_id in note_ids:
```
**Line 52:** Iterates through each note ID.

```python
        note = crud.get_note(db, note_id, include_deleted=False)
```
**Line 53:** Retrieves note from database (excludes deleted notes).

```python
        if note:
```
**Line 54:** Checks if note exists and isn't deleted.

```python
            items.append(schemas.Note.model_validate(note))
```
**Line 55:** Converts and adds note to results list.

```python
    return items
```
**Line 56:** Returns list of recently viewed notes.

```python
@app.get("/notes/{note_id}", response_model=schemas.Note, dependencies=[Depends(rate_limiter)])
```
**Line 59:** Defines GET endpoint for retrieving a single note by ID. Path parameter `{note_id}`.

```python
async def read_note(
```
**Line 60:** Async function handler.

```python
    note_id: int,
```
**Line 61:** Path parameter: note ID (automatically converted to int by FastAPI).

```python
    request: Request,
```
**Line 62:** Request object for client IP.

```python
    db: Session = Depends(get_db),
```
**Line 63:** Database session.

```python
    cache_client: redis.Redis = Depends(redis_dependency),
```
**Line 64:** Redis client.

```python
    use_cache: bool = Query(default=True),
```
**Line 65:** Query parameter to enable/disable caching (default: True).

```python
    include_deleted: bool = Query(default=False),
```
**Line 66:** Query parameter to include deleted notes.

```python
) -> schemas.Note:
```
**Line 67:** Return type.

```python
    if use_cache:
```
**Line 68:** Checks if caching is enabled.

```python
        note_schema = await _safe_get_cached_note(cache_client, note_id)
```
**Line 69:** Attempts to get note from Redis cache.

```python
        if note_schema:
```
**Line 70:** Checks if note was found in cache (cache hit).

```python
            await _safe_push_recent(cache_client, request, note_id)
```
**Line 71:** Adds note to recently viewed list.

```python
            return note_schema
```
**Line 72:** Returns cached note immediately (avoids database query).

```python
    note = crud.get_note(db, note_id, include_deleted=include_deleted)
```
**Line 74:** Retrieves note from database (cache miss or cache disabled).

```python
    if not note:
```
**Line 75:** Checks if note doesn't exist.

```python
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Note not found")
```
**Line 76:** Raises 404 error if note not found.

```python
    note_schema = schemas.Note.model_validate(note)
```
**Line 78:** Converts database model to Pydantic schema.

```python
    await _safe_cache_note(cache_client, note_schema)
```
**Line 79:** Stores note in cache for future requests.

```python
    await _safe_push_recent(cache_client, request, note_id)
```
**Line 80:** Adds note to recently viewed list.

```python
    return note_schema
```
**Line 81:** Returns the note.

```python
@app.delete("/notes/{note_id}", response_model=schemas.Note, dependencies=[Depends(rate_limiter)])
```
**Line 84:** Defines DELETE endpoint for soft-deleting a note.

```python
async def delete_note(
```
**Line 85:** Async function handler.

```python
    note_id: int,
```
**Line 86:** Path parameter: note ID.

```python
    db: Session = Depends(get_db),
```
**Line 87:** Database session.

```python
    cache_client: redis.Redis = Depends(redis_dependency),
```
**Line 88:** Redis client.

```python
) -> schemas.Note:
```
**Line 89:** Return type.

```python
    note = crud.get_note(db, note_id, include_deleted=True)
```
**Line 90:** Retrieves note including deleted ones (to check if already deleted).

```python
    if not note or note.is_deleted:
```
**Line 91:** Checks if note doesn't exist or is already deleted.

```python
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Note not found")
```
**Line 92:** Raises 404 error.

```python
    note = crud.soft_delete_note(db, note)
```
**Line 94:** Performs soft delete (sets `is_deleted=True`).

```python
    note_schema = schemas.Note.model_validate(note)
```
**Line 95:** Converts to Pydantic schema.

```python
    await _safe_invalidate_cache(cache_client, note_id)
```
**Line 96:** Removes note from cache (since it's now deleted).

```python
    return note_schema
```
**Line 97:** Returns the soft-deleted note.

```python
async def _safe_cache_note(client: redis.Redis, note: schemas.Note) -> None:
```
**Line 100:** Helper function to safely cache a note (handles Redis errors gracefully).

```python
    if not client:
```
**Line 101:** Checks if Redis client is available.

```python
        return
```
**Line 102:** Returns early if no client (Redis unavailable).

```python
    try:
```
**Line 103:** Starts try block for error handling.

```python
        await cache_note(client, note)
```
**Line 104:** Attempts to cache the note.

```python
    except redis.RedisError:
```
**Line 105:** Catches any Redis errors.

```python
        pass
```
**Line 106:** Silently ignores errors (graceful degradation).

```python
async def _safe_get_cached_note(client: redis.Redis, note_id: int) -> Optional[schemas.Note]:
```
**Line 109:** Helper function to safely retrieve a cached note.

```python
    if not client:
```
**Line 110:** Checks if Redis client is available.

```python
        return None
```
**Line 111:** Returns None if no client.

```python
    try:
```
**Line 112:** Starts try block.

```python
        return await get_cached_note(client, note_id)
```
**Line 113:** Attempts to get note from cache.

```python
    except redis.RedisError:
```
**Line 114:** Catches Redis errors.

```python
        return None
```
**Line 115:** Returns None on error (cache miss).

```python
async def _safe_invalidate_cache(client: redis.Redis, note_id: int) -> None:
```
**Line 118:** Helper function to safely remove a note from cache.

```python
    if not client:
```
**Line 119:** Checks if Redis client is available.

```python
        return
```
**Line 120:** Returns early if no client.

```python
    try:
```
**Line 121:** Starts try block.

```python
        await invalidate_note_cache(client, note_id)
```
**Line 122:** Attempts to delete cache entry.

```python
    except redis.RedisError:
```
**Line 123:** Catches Redis errors.

```python
        pass
```
**Line 124:** Silently ignores errors.

```python
async def _safe_push_recent(client: redis.Redis, request: Request, note_id: int) -> None:
```
**Line 127:** Helper function to safely add a note to recent list.

```python
    if not client:
```
**Line 128:** Checks if Redis client is available.

```python
        return
```
**Line 129:** Returns early if no client.

```python
    if not request.client:
```
**Line 130:** Checks if request has client info (IP address).

```python
        return
```
**Line 131:** Returns early if no client info.

```python
    try:
```
**Line 132:** Starts try block.

```python
        await push_recent_note(client, request.client.host, note_id)
```
**Line 133:** Attempts to add note to recent list using client IP.

```python
    except redis.RedisError:
```
**Line 134:** Catches Redis errors.

```python
        pass
```
**Line 135:** Silently ignores errors.

```python
async def _safe_get_recent(client: redis.Redis, request: Request) -> List[int]:
```
**Line 138:** Helper function to safely get recent note IDs.

```python
    if not client or not request.client:
```
**Line 139:** Checks if both Redis client and request client info are available.

```python
        return []
```
**Line 140:** Returns empty list if either is missing.

```python
    try:
```
**Line 141:** Starts try block.

```python
        return await get_recent_notes(client, request.client.host)
```
**Line 142:** Attempts to get recent note IDs from Redis.

```python
    except redis.RedisError:
```
**Line 143:** Catches Redis errors.

```python
        return []
```
**Line 144:** Returns empty list on error.

---

## Summary

This Notes API demonstrates:

1. **Clean Architecture**: Separation of concerns with models, schemas, CRUD, and business logic in separate modules
2. **Dependency Injection**: FastAPI's `Depends` for testable, maintainable code
3. **Data Validation**: Pydantic models ensure data integrity
4. **Caching Strategy**: Redis caching with graceful fallback
5. **Rate Limiting**: Per-IP rate limiting with fail-safe behavior
6. **Soft Delete**: Data preservation with soft delete pattern
7. **Error Handling**: Comprehensive error handling with appropriate HTTP status codes
8. **Async/Await**: Modern Python async patterns for I/O operations

The codebase is production-ready, well-structured, and follows Python and FastAPI best practices.


