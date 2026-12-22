from collections.abc import Iterator

from sqlalchemy import event
from sqlmodel import Session, SQLModel, create_engine

from app.config import get_settings

_engine = None


def get_engine():
    global _engine
    if _engine is None:
        s = get_settings()
        s.data_dir.mkdir(parents=True, exist_ok=True)
        _engine = enable_sqlite_fks(
            create_engine(s.db_url, connect_args={"check_same_thread": False})
        )
    return _engine


def enable_sqlite_fks(engine):
    """SQLite ignores foreign keys (and ON DELETE CASCADE) unless enabled per connection."""

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn, _):
        dbapi_conn.execute("PRAGMA foreign_keys=ON")

    return engine


def set_engine(engine) -> None:
    """Used by tests to point the app at an isolated database."""
    global _engine
    _engine = engine


def init_db() -> None:
    from app import models  # noqa: F401  (register tables)

    SQLModel.metadata.create_all(get_engine())


def get_db() -> Iterator[Session]:
    with Session(get_engine()) as session:
        yield session
