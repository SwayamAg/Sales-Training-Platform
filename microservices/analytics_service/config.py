"""Configuration for analytics-service (port 8007). Variables use the ANALYTICS_ prefix."""
from pathlib import Path
from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    """Settings for this service, read from environment variables and the shared .env file at the project root."""
    model_config = SettingsConfigDict(env_file=PROJECT_ROOT / ".env", env_prefix="ANALYTICS_", extra="ignore")

    service_name: str = "analytics-service"
    port: int = 8007
    host: str = "127.0.0.1"
    project_root: Path = PROJECT_ROOT

    # Reads only through the owners' APIs, never their tables
    assessment_service_url: str = "http://127.0.0.1:8005"
    roleplay_service_url: str = "http://127.0.0.1:8006"
    monolith_url: str = "http://127.0.0.1:8010"
    auth_url: str = "http://127.0.0.1:8001"  # core-auth-service: users and teams
    upstream_timeout: float = 30.0
    auth_secret: str = Field("", validation_alias=AliasChoices("ANALYTICS_AUTH_SECRET", "TRAINING_AUTH_SECRET"))

    llm_enabled: bool = True
    llm_timeout: float = 90.0
    ollama_mode: str = Field("local", validation_alias=AliasChoices("ANALYTICS_OLLAMA_MODE", "TRAINING_OLLAMA_MODE"))
    ollama_model: str = Field("llama3.2", validation_alias=AliasChoices("ANALYTICS_OLLAMA_MODEL", "TRAINING_OLLAMA_MODEL"))
    local_ollama_endpoint: str = Field(
        "http://127.0.0.1:11434/api/chat",
        validation_alias=AliasChoices("ANALYTICS_LOCAL_OLLAMA_ENDPOINT", "TRAINING_LOCAL_OLLAMA_ENDPOINT"))
    ollama_endpoint: str = Field(
        "https://api.ollama.com/v1/chat/completions",
        validation_alias=AliasChoices("ANALYTICS_OLLAMA_ENDPOINT", "TRAINING_OLLAMA_ENDPOINT"))
    ollama_api_key: str = Field("", validation_alias=AliasChoices("ANALYTICS_OLLAMA_API_KEY", "TRAINING_OLLAMA_API_KEY"))


settings = Settings()
