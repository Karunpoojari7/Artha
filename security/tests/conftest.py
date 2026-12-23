"""Pytest fixtures for ARTHA Security Engineering Centre tests."""

import sys
from collections.abc import Generator
from pathlib import Path

_BACKEND_DIR = str(Path(__file__).resolve().parents[2] / "backend")
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)

import pytest
from app.core import database as db_module
from app.core.config import get_settings
from app.core.rate_limit import auth_rate_limiter
from app.main import create_app
from app.models import Base
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker


@pytest.fixture()
def sec_db_path(tmp_path: Path) -> Path:
    return tmp_path / "artha_security_suite.sqlite"


@pytest.fixture()
def sec_engine(sec_db_path: Path) -> Generator[Engine, None, None]:
    engine = create_engine(
        f"sqlite:///{sec_db_path}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    try:
        yield engine
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def sec_client(
    monkeypatch: pytest.MonkeyPatch, sec_engine: Engine, sec_db_path: Path
) -> Generator[TestClient, None, None]:
    monkeypatch.setenv("ARTHA_ENV", "test")
    monkeypatch.setenv("ARTHA_DATABASE_URL", f"sqlite:///{sec_db_path}")
    get_settings.cache_clear()
    auth_rate_limiter.reset()
    monkeypatch.setattr(db_module, "engine", sec_engine)
    monkeypatch.setattr(
        db_module,
        "SessionLocal",
        sessionmaker(bind=sec_engine, autoflush=False, autocommit=False, expire_on_commit=False),
    )

    app = create_app()
    with TestClient(app) as test_client:
        yield test_client

    auth_rate_limiter.reset()
    get_settings.cache_clear()
