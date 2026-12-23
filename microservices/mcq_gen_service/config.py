"""Configuration for mcq-gen-service (port 8003). Variables use the MCQ_ prefix."""
from pathlib import Path
from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
SERVICE_DIR = Path(__file__).resolve().parent


class Settings(BaseSettings):
    # MCQ_* variables configure this service; the Ollama settings also accept the
    # monolith's TRAINING_* names so one .env serves both.
    """Settings for this service, read from environment variables and the shared .env file at the project root."""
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
    # One call writes at most llm_batch_size questions: a 7B local model asked for 30 at once ran past
    # the timeout and the context window, so most questions fell back to templates. Each call may wait
    # behind a video-script call for the one local model, hence the long timeout.
    llm_timeout: float = 300.0
    llm_num_ctx: int = 8192  # passages (~3k tokens) + a batch's answer; Ollama's default would cut the prompt
    llm_batch_size: int = 5
    llm_budget_seconds: float = 480.0  # no new model call after this; templates top up the rest (worst case
    # budget + one call's timeout, under the gateway's question_timeout and the v2 proxy's 900 s)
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
        """Create the folders this service writes to, if they do not exist yet."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)


settings = Settings()
settings.init_dirs()
