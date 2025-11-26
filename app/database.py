from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

from .config import get_settings

# Load DB config once.
settings = get_settings()

# Engine handles the actual database connection pooling.
engine = create_engine(
    settings.database_url,
    connect_args={"check_same_thread": False} if "sqlite" in settings.database_url else {},
)
# Session factory used to create scoped sessions per request.
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
# Base class that ORM models inherit from.
Base = declarative_base()


def get_db():
    """Provide a database session per-request and ensure it is closed."""
    # Instantiate a new session for the current request context.
    db = SessionLocal()
    try:
        # Yield control back to FastAPI so dependency injection can use it.
        yield db
    finally:
        # Close the session to release the connection.
        db.close()


