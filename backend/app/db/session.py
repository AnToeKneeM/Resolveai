"""Engine and session setup."""
from pathlib import Path

from sqlalchemy import Engine, create_engine, event, make_url
from sqlalchemy.orm import Session, sessionmaker

PROJECT_ROOT = Path(__file__).resolve().parents[3]


def resolve_url(url: str):
    """Anchor relative SQLite paths to the repo root, not the launch folder."""
    parsed = make_url(url)
    if parsed.get_backend_name() != "sqlite" or parsed.database in (None, "", ":memory:"):
        return parsed
    # Joining with an absolute path returns that absolute path unchanged.
    return parsed.set(database=str((PROJECT_ROOT / parsed.database).resolve()))


def make_engine(url: str) -> Engine:
    engine = create_engine(resolve_url(url))
    if engine.dialect.name == "sqlite":

        @event.listens_for(engine, "connect")
        def enable_foreign_keys(connection, _record):
            # SQLite ignores foreign keys unless every connection opts in.
            connection.execute("PRAGMA foreign_keys=ON")

    return engine


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(engine, expire_on_commit=False)
