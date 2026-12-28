"""Typed settings from environment variables or the repo-root .env."""
import secrets
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")

    llm_mode: Literal["mock", "live"] = "mock"
    llm_provider: Literal["anthropic"] = "anthropic"
    llm_model: str = ""
    llm_api_key: SecretStr = SecretStr("")  # masked in logs and reprs
    llm_timeout_seconds: float = Field(60, gt=0, le=120)
    agent_max_steps: int = Field(6, ge=1, le=15)
    database_url: str = "sqlite:///./resolveai.db"
    # Signs the sign-in cookie. A short or empty value would make cookies forgeable.
    session_secret: SecretStr = Field(
        default_factory=lambda: SecretStr(secrets.token_hex(32)), min_length=32
    )

    session_cookie_secure: bool = False  # set to true when served over HTTPS
    # Refusing other host names stops a malicious site from reaching this server by
    # pointing its own domain at 127.0.0.1 (DNS rebinding).
    allowed_hosts: list[str] = ["localhost", "127.0.0.1"]
    chat_messages_per_minute: int = Field(20, ge=1)

    @model_validator(mode="after")
    def live_mode_needs_credentials(self):
        # Fail at startup instead of silently falling back to mock.
        if self.llm_mode == "live" and not (
            self.llm_model and self.llm_api_key.get_secret_value()
        ):
            raise ValueError("live mode requires LLM_MODEL and LLM_API_KEY")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
