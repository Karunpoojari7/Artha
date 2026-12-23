"""Shared pytest fixtures for ARTHA backend tests."""

from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from app.core import database as db_module
from app.core.config import get_settings
from app.main import create_app
from app.models import Base


@pytest.fixture()
def test_db_path(tmp_path: Path) -> Path:
    return tmp_path / "artha_test.sqlite"


@pytest.fixture()
def test_engine(test_db_path: Path) -> Generator[Engine, None, None]:
    engine = create_engine(
        f"sqlite:///{test_db_path}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    try:
        yield engine
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def client(
    monkeypatch: pytest.MonkeyPatch, test_engine: Engine, test_db_path: Path
) -> Generator[TestClient, None, None]:
    monkeypatch.setenv("ARTHA_ENV", "test")
    monkeypatch.setenv("ARTHA_DATABASE_URL", f"sqlite:///{test_db_path}")
    get_settings.cache_clear()
    monkeypatch.setattr(db_module, "engine", test_engine)
    monkeypatch.setattr(
        db_module,
        "SessionLocal",
        sessionmaker(bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False),
    )

    app = create_app()
    with TestClient(app) as test_client:
        yield test_client

    get_settings.cache_clear()
