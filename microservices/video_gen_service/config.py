from pathlib import Path
from typing import List
from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
SERVICE_DIR = Path(__file__).resolve().parent


class Settings(BaseSettings):
    # VIDEO_* variables configure this service; the Ollama settings also accept the
    # monolith's TRAINING_* names so one .env serves every service.
    model_config = SettingsConfigDict(env_file=PROJECT_ROOT / ".env", env_prefix="VIDEO_", extra="ignore")

    service_name: str = "video-gen-service"
    port: int = 8004
    host: str = "127.0.0.1"

    project_root: Path = PROJECT_ROOT
    db_path: Path = SERVICE_DIR / "data" / "video_service.db"
    # Same folder the monolith serves at /generated, so rendered previews play in the current UI
    generated_dir: Path = PROJECT_ROOT / "generated"
    legacy_db_path: Path = PROJECT_ROOT / "training.db"

    # Render workers run in separate processes so encoding never blocks the API
    workers: int = 1
    shutdown_grace_seconds: float = 20.0  # renders under way get this long to finish on shutdown
    fps: int = 2  # slides are still images; 2 fps keeps files small and encoding fast
    # Narration engines, tried in order per scene: edge (Microsoft neural voices, needs
    # internet), sapi (Windows built-in voices), silent (timed silence, always works)
    tts_engines: List[str] = ["edge", "sapi", "silent"]
    tts_timeout: float = 45.0

    # Script generation (grounded in pdf-service chunks)
    pdf_service_url: str = "http://127.0.0.1:8002"
    pdf_service_timeout: float = 10.0
    max_passages: int = 6
    passage_chars: int = 1800
    llm_enabled: bool = True
    llm_timeout: float = 120.0
    ollama_mode: str = Field("local", validation_alias=AliasChoices("VIDEO_OLLAMA_MODE", "TRAINING_OLLAMA_MODE"))
    ollama_model: str = Field("llama3.2", validation_alias=AliasChoices("VIDEO_OLLAMA_MODEL", "TRAINING_OLLAMA_MODEL"))
    local_ollama_endpoint: str = Field(
        "http://127.0.0.1:11434/api/chat",
        validation_alias=AliasChoices("VIDEO_LOCAL_OLLAMA_ENDPOINT", "TRAINING_LOCAL_OLLAMA_ENDPOINT"))
    ollama_endpoint: str = Field(
        "https://api.ollama.com/v1/chat/completions",
        validation_alias=AliasChoices("VIDEO_OLLAMA_ENDPOINT", "TRAINING_OLLAMA_ENDPOINT"))
    ollama_api_key: str = Field("", validation_alias=AliasChoices("VIDEO_OLLAMA_API_KEY", "TRAINING_OLLAMA_API_KEY"))

    def init_dirs(self):
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.generated_dir.mkdir(parents=True, exist_ok=True)


settings = Settings()
settings.init_dirs()
