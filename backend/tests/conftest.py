import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, create_engine

from app import db
from app.main import create_app


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    from app.config import get_settings

    get_settings.cache_clear()
    engine = db.enable_sqlite_fks(
        create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    )
    db.set_engine(engine)
    from app import models  # noqa: F401

    SQLModel.metadata.create_all(engine)

    from qdrant_client import QdrantClient

    from app.llm.fake import FakeLLM
    from app.llm.router import LLMRouter, set_llm
    from app.rag.reranker import NoopReranker
    from app.rag.vector_repo import VectorRepository
    from app.services.container import set_overrides
    from tests.fakes import HashEmbedder

    repo = VectorRepository(QdrantClient(":memory:"), "chunks", HashEmbedder())
    repo.ensure_collection()
    fake = FakeLLM()
    set_overrides(vector=repo, reranker=NoopReranker())
    set_llm(LLMRouter([fake]))
    with TestClient(create_app()) as c:
        c.repo, c.llm = repo, fake
        yield c
    set_overrides()
    set_llm(None)
    db.set_engine(None)
    get_settings.cache_clear()


def register(client, username: str, password: str = "password123"):
    """Register a user and return auth headers for them."""
    r = client.post("/auth/register", json={"username": username, "password": password})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {client.cookies.get('access_token')}"}


@pytest.fixture()
def two_users(client):
    a = register(client, "alice")
    client.cookies.clear()
    b = register(client, "bob")
    client.cookies.clear()
    return a, b
