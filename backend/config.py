from functools import lru_cache
from pathlib import Path
import os
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    # .env is shared with the microservices (VIDEO_*, GATEWAY_*, ...): ignore keys that are not ours
    model_config = SettingsConfigDict(env_file=".env", env_prefix="TRAINING_", extra="ignore")

    app_name: str = "Canara HSBC Life Sales Training API"
    database_url: str = Field(default=f"sqlite:///{ROOT_DIR / 'training.db'}")
    upload_dir: Path = Field(default=ROOT_DIR / "uploads")
    generated_dir: Path = Field(default=ROOT_DIR / "generated")
    ollama_model: str = Field(default_factory=lambda: os.getenv("TRAINING_OLLAMA_MODEL", "llama3.2"))
    ollama_mode: str = Field(default_factory=lambda: os.getenv("TRAINING_OLLAMA_MODE", "local"))
    local_ollama_endpoint: str = Field(default_factory=lambda: os.getenv("TRAINING_LOCAL_OLLAMA_ENDPOINT", "http://127.0.0.1:11434/api/chat"))
    ollama_api_key: str = Field(default_factory=lambda: os.getenv("TRAINING_OLLAMA_API_KEY", ""))
    ollama_endpoint: str = Field(default_factory=lambda: os.getenv("TRAINING_OLLAMA_ENDPOINT", "https://api.ollama.com/v1/chat/completions"))
    allow_ai_fallback: bool = True
    elevenlabs_api_key: str = Field(default_factory=lambda: os.getenv("TRAINING_ELEVENLABS_API_KEY", ""))
    # Signing key for login tokens. When unset, a random key is generated once
    # and kept in .auth_secret at the project root (see backend/auth.py).
    auth_secret: str = Field(default_factory=lambda: os.getenv("TRAINING_AUTH_SECRET", ""))
    core_auth_url: str = Field(default_factory=lambda: os.getenv("TRAINING_CORE_AUTH_URL", "http://127.0.0.1:8001"))


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    settings.generated_dir.mkdir(parents=True, exist_ok=True)
    return settings
