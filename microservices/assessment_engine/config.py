"""Configuration for assessment-engine (port 8005). Variables use the ASSESSMENT_ prefix."""
from pathlib import Path
from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
SERVICE_DIR = Path(__file__).resolve().parent


class Settings(BaseSettings):
    """Settings for this service, read from environment variables and the shared .env file at the project root."""
    model_config = SettingsConfigDict(env_file=PROJECT_ROOT / ".env", env_prefix="ASSESSMENT_", extra="ignore")

    service_name: str = "assessment-engine"
    port: int = 8005
    host: str = "127.0.0.1"
    project_root: Path = PROJECT_ROOT

    # Own database. On first start, tests, test attempts and proctor events are copied out of
    # the monolith's training.db (legacy_db_path), which is only read.
    database_url: str = f"sqlite:///{(SERVICE_DIR / 'data' / 'assessment.db').as_posix()}"
    legacy_db_path: Path = PROJECT_ROOT / "training.db"
    analytics_url: str = "http://127.0.0.1:8007"
    roleplay_url: str = "http://127.0.0.1:8006"  # performance-based lead assignment runs after each graded test

    # The monolith still owns users, teams and learning assets (read via /api/internal)
    monolith_url: str = "http://127.0.0.1:8010"
    auth_url: str = "http://127.0.0.1:8001"  # core-auth-service: users and teams
    monolith_timeout: float = 10.0
    # A submission this long after the time limit is flagged "overtime" (the countdown runs in the browser)
    overtime_grace_seconds: int = 120
    auth_secret: str = Field("", validation_alias=AliasChoices("ASSESSMENT_AUTH_SECRET", "TRAINING_AUTH_SECRET"))

    # Soft-skill feedback on written answers
    llm_enabled: bool = True
    llm_timeout: float = 90.0
    ollama_mode: str = Field("local", validation_alias=AliasChoices("ASSESSMENT_OLLAMA_MODE", "TRAINING_OLLAMA_MODE"))
    ollama_model: str = Field("llama3.2", validation_alias=AliasChoices("ASSESSMENT_OLLAMA_MODEL", "TRAINING_OLLAMA_MODEL"))
    local_ollama_endpoint: str = Field(
        "http://127.0.0.1:11434/api/chat",
        validation_alias=AliasChoices("ASSESSMENT_LOCAL_OLLAMA_ENDPOINT", "TRAINING_LOCAL_OLLAMA_ENDPOINT"))
    ollama_endpoint: str = Field(
        "https://api.ollama.com/v1/chat/completions",
        validation_alias=AliasChoices("ASSESSMENT_OLLAMA_ENDPOINT", "TRAINING_OLLAMA_ENDPOINT"))
    ollama_api_key: str = Field("", validation_alias=AliasChoices("ASSESSMENT_OLLAMA_API_KEY", "TRAINING_OLLAMA_API_KEY"))


settings = Settings()
