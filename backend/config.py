from functools import lru_cache
from pathlib import Path
import os
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="TRAINING_")

    app_name: str = "Canara HSBC Life Sales Training API"
    database_url: str = Field(default=f"sqlite:///{ROOT_DIR / 'training.db'}")
    upload_dir: Path = Field(default=ROOT_DIR / "uploads")
    generated_dir: Path = Field(default=ROOT_DIR / "generated")
    llm_provider: str = Field(default_factory=lambda: os.getenv("LLM_PROVIDER", "ollama"))
    ollama_base_url: str = Field(default_factory=lambda: os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"))
    ollama_model: str = Field(default_factory=lambda: os.getenv("OLLAMA_MODEL", os.getenv("TRAINING_OLLAMA_MODEL", "gemma4:e2b-it-qat")))
    ollama_mode: str = Field(default_factory=lambda: os.getenv("TRAINING_OLLAMA_MODE", "local"))
    local_ollama_endpoint: str = Field(default_factory=lambda: os.getenv("TRAINING_LOCAL_OLLAMA_ENDPOINT", f"{os.getenv('OLLAMA_BASE_URL', 'http://127.0.0.1:11434')}/api/chat"))
    ollama_api_key: str = Field(default_factory=lambda: os.getenv("TRAINING_OLLAMA_API_KEY", ""))
    ollama_endpoint: str = Field(default_factory=lambda: os.getenv("TRAINING_OLLAMA_ENDPOINT", "https://api.ollama.com/v1/chat/completions"))
    allow_ai_fallback: bool = True
    elevenlabs_api_key: str = Field(default_factory=lambda: os.getenv("TRAINING_ELEVENLABS_API_KEY", ""))
    # Signing key for login tokens. When unset, a random key is generated once
    # and kept in .auth_secret at the project root (see backend/auth.py).
    auth_secret: str = Field(default_factory=lambda: os.getenv("TRAINING_AUTH_SECRET", ""))


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    settings.generated_dir.mkdir(parents=True, exist_ok=True)
    return settings
