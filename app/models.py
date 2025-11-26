import datetime as dt
from sqlalchemy import Column, DateTime, Integer, String, Text, Boolean
from sqlalchemy.dialects.sqlite import JSON as SQLiteJSON
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.types import JSON

from .database import Base

# SQLite prior to 3.38 lacks native JSON, but SQLAlchemy emulates it via JSON/SQLiteJSON.
JsonType = JSON().with_variant(SQLiteJSON(), "sqlite").with_variant(JSONB(), "postgresql")


class Note(Base):
    __tablename__ = "notes"
    # Surrogate primary key for stable lookups.
    id = Column(Integer, primary_key=True, index=True)
    # Human-readable title bounded to 100 chars per business rules.
    title = Column(String(100), nullable=False)
    # Free-form note content (TEXT handles large payloads).
    content = Column(Text, nullable=False)
    # Optional list of tags stored as JSON (works across DBs).
    tags = Column(JsonType, nullable=True, default=list)
    # Creation timestamp set automatically on insert.
    created_at = Column(DateTime, default=dt.datetime.utcnow, nullable=False)
    # Last update timestamp automatically touched on write.
    updated_at = Column(
        DateTime,
        default=dt.datetime.utcnow,
        onupdate=dt.datetime.utcnow,
        nullable=False,
    )
    # Soft-delete flag prevents hard data loss.
    is_deleted = Column(Boolean, default=False, nullable=False)
    # Tracks when the delete happened (null until deleted).
    deleted_at = Column(DateTime, nullable=True)


