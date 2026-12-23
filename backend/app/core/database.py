"""Database engine, session management, and health check utilities."""

import logging
from collections.abc import Generator

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings

logger = logging.getLogger("artha.database")


def create_db_engine(settings: Settings | None = None) -> Engine:
    """Create SQLAlchemy engine configured for PostgreSQL or test SQLite."""
    cfg = settings or get_settings()
    connect_args: dict[str, object] = {}
    if cfg.database_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
    return create_engine(
        cfg.database_url,
        pool_pre_ping=True,
        connect_args=connect_args,
    )


engine = create_db_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped SQLAlchemy session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_database_health(db_engine: Engine | None = None) -> dict[str, str]:
    """Verify database connectivity without exposing credentials or DSNs."""
    target_engine = db_engine or engine
    try:
        with target_engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"status": "healthy"}
    except (SQLAlchemyError, OSError) as exc:
        logger.warning("Database health check failed: %s", type(exc).__name__)
        return {"status": "unavailable", "detail": type(exc).__name__}
