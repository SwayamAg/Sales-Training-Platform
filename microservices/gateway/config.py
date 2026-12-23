"""Configuration for the API gateway (port 8000). Variables use the GATEWAY_ prefix."""
from pathlib import Path
from typing import List
from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
SERVICE_DIR = Path(__file__).resolve().parent


class Settings(BaseSettings):
    """Settings for this service, read from environment variables and the shared .env file at the project root."""
    model_config = SettingsConfigDict(env_file=PROJECT_ROOT / ".env", env_prefix="GATEWAY_", extra="ignore")

    service_name: str = "api-gateway"
    port: int = 8000
    host: str = "127.0.0.1"
    project_root: Path = PROJECT_ROOT
    db_path: Path = SERVICE_DIR / "data" / "gateway.db"

    # Upstreams. The monolith moves off :8000, which the gateway now owns.
    auth_url: str = "http://127.0.0.1:8001"
    monolith_url: str = "http://127.0.0.1:8010"
    pdf_service_url: str = "http://127.0.0.1:8002"
    mcq_service_url: str = "http://127.0.0.1:8003"
    video_service_url: str = "http://127.0.0.1:8004"
    assessment_service_url: str = "http://127.0.0.1:8005"
    roleplay_service_url: str = "http://127.0.0.1:8006"
    analytics_service_url: str = "http://127.0.0.1:8007"
    upstream_timeout: float = 300.0  # AI generation can take minutes
    question_timeout: float = 900.0  # question generation asks the model in batches of 5, one after another

    # Same signing secret as the monolith (TRAINING_AUTH_SECRET or .auth_secret); used to
    # derive the service token for the monolith's /api/internal routes
    auth_secret: str = Field("", validation_alias=AliasChoices("GATEWAY_AUTH_SECRET", "TRAINING_AUTH_SECRET"))
    identity_cache_seconds: float = 30.0

    # SEC-08: the v2 UI (frontend-v2/serve.py on :8011) forwards every call to the gateway, so the
    # browser stays on one origin and no CORS is needed. To let a UI on another host call the
    # gateway directly, set GATEWAY_CORS_ORIGINS='["https://training.example.com"]'; never "*".
    cors_origins: List[str] = []
    render_poll_seconds: float = 5.0
    import_legacy_questions_on_start: bool = True
    # Grounded content made when an upload asks for "generate now"
    auto_questions: int = 10
    # Video course scripts (video-gen-service's script engine): how long the gateway keeps collecting
    # finished scripts before it stops waiting (the course itself carries on in video-gen-service)
    course_timeout_seconds: float = 3600.0
    # auto: tries local/cloud LLM first, gracefully falls back to template if LLM encounters issues
    course_engine: str = "auto"
    # Draw each finished script into an MP4 preview with the vector animation engine (vector-anim-engine/)
    render_scripts: bool = True

    def init_dirs(self):
        """Create the folders this service writes to, if they do not exist yet."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)


settings = Settings()
settings.init_dirs()
