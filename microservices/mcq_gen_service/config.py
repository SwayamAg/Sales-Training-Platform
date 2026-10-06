from pathlib import Path
from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
SERVICE_DIR = Path(__file__).resolve().parent


class Settings(BaseSettings):
    # MCQ_* variables configure this service; the Ollama settings also accept the
    # monolith's TRAINING_* names so one .env serves both.
    model_config = SettingsConfigDict(env_file=PROJECT_ROOT / ".env", env_prefix="MCQ_", extra="ignore")

    service_name: str = "mcq-gen-service"
    port: int = 8003
    host: str = "127.0.0.1"

    project_root: Path = PROJECT_ROOT
    db_path: Path = SERVICE_DIR / "data" / "mcq_service.db"
    legacy_db_path: Path = PROJECT_ROOT / "training.db"

    # Upstream pdf-service, the source of grounded chunks
    pdf_service_url: str = "http://127.0.0.1:8002"
    pdf_service_timeout: float = 10.0

    # LLM (Ollama local or cloud)
    llm_enabled: bool = True
    llm_timeout: float = 90.0
    ollama_mode: str = Field("local", validation_alias=AliasChoices("MCQ_OLLAMA_MODE", "TRAINING_OLLAMA_MODE"))
    ollama_model: str = Field("llama3.2", validation_alias=AliasChoices("MCQ_OLLAMA_MODEL", "TRAINING_OLLAMA_MODEL"))
    local_ollama_endpoint: str = Field(
        "http://127.0.0.1:11434/api/chat",
        validation_alias=AliasChoices("MCQ_LOCAL_OLLAMA_ENDPOINT", "TRAINING_LOCAL_OLLAMA_ENDPOINT"))
    ollama_endpoint: str = Field(
        "https://api.ollama.com/v1/chat/completions",
        validation_alias=AliasChoices("MCQ_OLLAMA_ENDPOINT", "TRAINING_OLLAMA_ENDPOINT"))
    ollama_api_key: str = Field("", validation_alias=AliasChoices("MCQ_OLLAMA_API_KEY", "TRAINING_OLLAMA_API_KEY"))

    # Retrieval
    max_passages: int = 6
    passage_chars: int = 1800

    def init_dirs(self):
        self.db_path.parent.mkdir(parents=True, exist_ok=True)


settings = Settings()
settings.init_dirs()
