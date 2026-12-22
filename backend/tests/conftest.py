import pytest
from fastapi.testclient import TestClient
from sqlmodel import SQLModel, create_engine
from sqlalchemy.pool import StaticPool

from app import db
from app.main import create_app


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    from app.config import get_settings

    get_settings.cache_clear()
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    db.set_engine(engine)
    from app import models  # noqa: F401

    SQLModel.metadata.create_all(engine)
    with TestClient(create_app()) as c:
        yield c
    db.set_engine(None)
    get_settings.cache_clear()
