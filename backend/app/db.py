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

    engine = get_engine()
    SQLModel.metadata.create_all(engine)
    _add_missing_columns(engine)


def _add_missing_columns(engine) -> None:
    """create_all never alters existing tables: add columns introduced after a DB was
    created (nullable / defaulted only). Enough for this project; use Alembic beyond."""
    from sqlalchemy import inspect, text

    insp = inspect(engine)
    with engine.begin() as conn:
        for table in SQLModel.metadata.sorted_tables:
            if not insp.has_table(table.name):
                continue
            have = {c["name"] for c in insp.get_columns(table.name)}
            for col in table.columns:
                if col.name in have:
                    continue
                default = (
                    col.default.arg
                    if col.default is not None and not callable(col.default.arg)
                    else None
                )
                ddl = f'ALTER TABLE "{table.name}" ADD COLUMN "{col.name}" {col.type.compile(engine.dialect)}'
                if default is not None:
                    ddl += " DEFAULT " + (
                        f"'{default}'" if isinstance(default, str) else str(default)
                    )
                conn.execute(text(ddl))


def get_db() -> Iterator[Session]:
    with Session(get_engine()) as session:
        yield session
