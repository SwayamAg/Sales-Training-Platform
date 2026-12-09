from pathlib import Path
from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
SERVICE_DIR = Path(__file__).resolve().parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=PROJECT_ROOT / ".env", env_prefix="ROLEPLAY_", extra="ignore")

    service_name: str = "roleplay-service"
    port: int = 8006
    host: str = "127.0.0.1"
    project_root: Path = PROJECT_ROOT

    # Own database. On first start, leads and call attempts are copied out of the monolith's
    # training.db (legacy_db_path), which is only read.
    database_url: str = f"sqlite:///{(SERVICE_DIR / 'data' / 'roleplay.db').as_posix()}"
    legacy_db_path: Path = PROJECT_ROOT / "training.db"
    # Call attempts are listed together with test attempts (bootstrap); ids start here so they never collide
    attempt_id_base: int = 1_000_000_000
    analytics_url: str = "http://127.0.0.1:8007"

    monolith_url: str = "http://127.0.0.1:8010"
    auth_url: str = "http://127.0.0.1:8001"  # core-auth-service: users and teams
    monolith_timeout: float = 10.0
    auth_secret: str = Field("", validation_alias=AliasChoices("ROLEPLAY_AUTH_SECRET", "TRAINING_AUTH_SECRET"))

    # Live-call voice
    tts_max_chars: int = 600       # one customer line; longer requests are refused
    tts_timeout: float = 20.0
    tts_engine: str = "pivo"     # pivo (local CPU model, edge-tts as fallback) or edge
    lead_upload_max_rows: int = 5000

    llm_enabled: bool = True
    llm_timeout: float = 60.0
    ollama_mode: str = Field("local", validation_alias=AliasChoices("ROLEPLAY_OLLAMA_MODE", "TRAINING_OLLAMA_MODE"))
    ollama_model: str = Field("llama3.2", validation_alias=AliasChoices("ROLEPLAY_OLLAMA_MODEL", "TRAINING_OLLAMA_MODEL"))
    local_ollama_endpoint: str = Field(
        "http://127.0.0.1:11434/api/chat",
        validation_alias=AliasChoices("ROLEPLAY_LOCAL_OLLAMA_ENDPOINT", "TRAINING_LOCAL_OLLAMA_ENDPOINT"))
    ollama_endpoint: str = Field(
        "https://api.ollama.com/v1/chat/completions",
        validation_alias=AliasChoices("ROLEPLAY_OLLAMA_ENDPOINT", "TRAINING_OLLAMA_ENDPOINT"))
    ollama_api_key: str = Field("", validation_alias=AliasChoices("ROLEPLAY_OLLAMA_API_KEY", "TRAINING_OLLAMA_API_KEY"))


settings = Settings()
