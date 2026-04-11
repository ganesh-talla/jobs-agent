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
    # OpenAI-compatible servers (Ollama, LM Studio, vLLM, etc.): e.g. http://127.0.0.1:11434/v1
    openai_base_url: Optional[str] = None
    openai_model: str = "gpt-4o-mini"
    # Many local stacks do not support response_format json_object; set false for Gemma/Ollama if scoring fails.
    openai_use_json_object: bool = True
    cors_origins: str = "http://127.0.0.1:5173,http://localhost:5173"
    log_level: str = "INFO"


def get_settings() -> Settings:
    return Settings()
