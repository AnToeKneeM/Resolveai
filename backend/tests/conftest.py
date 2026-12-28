from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.db.models import Base
from app.db.seed import seed
from app.db.session import make_engine, make_session_factory
from app.main import create_app

NOW = datetime(2026, 1, 15, 9, 0, tzinfo=UTC)


@pytest.fixture
def engine(tmp_path):
    """A throwaway database file, so tests never touch the real one."""
    engine = make_engine(f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()  # Windows cannot delete a file that is still open


@pytest.fixture
def session(engine):
    with make_session_factory(engine)() as session:
        yield session


@pytest.fixture
def seeded(session):
    seed(session, now=NOW)
    session.commit()
    return session


@pytest.fixture
def sign_in(seeded, engine):
    """Returns a function giving an API client signed in as a username."""
    url = engine.url.render_as_string()
    app = create_app(Settings(_env_file=None, database_url=url))
    with TestClient(app) as running:

        def as_user(username: str | None = None) -> TestClient:
            client = TestClient(running.app, base_url="http://localhost")  # own cookies per person
            if username:
                assert client.post("/api/session", json={"username": username}).is_success
            return client

        yield as_user
