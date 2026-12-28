import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.config import Settings
from app.main import create_app


def make(**kw):
    return Settings(_env_file=None, **kw)


def test_health_reports_mode():
    client = TestClient(create_app(make(llm_mode="mock")), base_url="http://localhost")
    assert client.get("/api/health").json() == {"status": "ok", "llm_mode": "mock"}


def test_live_mode_without_key_is_rejected():
    with pytest.raises(ValidationError):
        make(llm_mode="live", llm_model="some-model", llm_api_key="")


def test_api_key_is_masked():
    assert "sk-secret" not in repr(make(llm_api_key="sk-secret"))


def test_step_limit_is_bounded():
    with pytest.raises(ValidationError):
        make(agent_max_steps=100)
