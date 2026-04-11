from pathlib import Path
from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "sqlite:///./data/app.db"
    repo_root: Path = _repo_root()
    base_resume_path: str = "data/samples/base_resume_8y.md"
    tailored_dir: str = "data/tailored"
    api_token: Optional[str] = None
    openai_api_key: Optional[str] = None
    openai_model: str = "gpt-4o-mini"
    cors_origins: str = "http://127.0.0.1:5173,http://localhost:5173"


def get_settings() -> Settings:
    return Settings()
