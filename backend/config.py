"""Configuration for the monolith backend (port 8010). Variables use the TRAINING_ prefix."""
from functools import lru_cache
from pathlib import Path
import os
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    # .env is shared with the microservices (VIDEO_*, GATEWAY_*, ...): ignore keys that are not ours
    """Settings for the monolith, read from environment variables and the .env file."""
    model_config = SettingsConfigDict(env_file=".env", env_prefix="TRAINING_", extra="ignore")

    app_name: str = "Canara HSBC Life Sales Training API"
    database_url: str = Field(default=f"sqlite:///{ROOT_DIR / 'training.db'}")
    upload_dir: Path = Field(default=ROOT_DIR / "uploads")
    # New output (rendered MP4s, scripts) goes to OUTPUT/, next to uploads/. Older files stay in a
    # sibling generated/ folder and are still served from there (media_dirs).
    generated_dir: Path = Field(default=ROOT_DIR / "OUTPUT")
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
    core_auth_url: str = Field(default_factory=lambda: os.getenv("TRAINING_CORE_AUTH_URL", "http://127.0.0.1:8001"))

    @property
    def media_dirs(self) -> list:
        """Where rendered media is looked up: the output folder first, then the older generated/ beside it."""
        legacy = self.generated_dir.parent / "generated"
        return [self.generated_dir] if legacy == self.generated_dir else [self.generated_dir, legacy]


@lru_cache
def get_settings() -> Settings:
    """Return the settings (cached) and make sure the upload and output folders exist."""
    settings = Settings()
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    settings.generated_dir.mkdir(parents=True, exist_ok=True)
    return settings
