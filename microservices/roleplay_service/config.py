"""Configuration for roleplay-service (port 8006). Variables use the ROLEPLAY_ prefix."""
from pathlib import Path
from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
SERVICE_DIR = Path(__file__).resolve().parent


class Settings(BaseSettings):
    """Settings for this service, read from environment variables and the shared .env file at the project root."""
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
    assessment_service_url: str = "http://127.0.0.1:8005"  # test results for performance-based lead assignment
    auto_assign_on_results: bool = True  # re-run lead matching after each graded test and scored call

    monolith_url: str = "http://127.0.0.1:8010"
    auth_url: str = "http://127.0.0.1:8001"  # core-auth-service: users and teams
    monolith_timeout: float = 10.0
    auth_secret: str = Field("", validation_alias=AliasChoices("ROLEPLAY_AUTH_SECRET", "TRAINING_AUTH_SECRET"))

    # Live-call voice
    tts_max_chars: int = 600       # one customer line; longer requests are refused
    tts_timeout: float = 20.0
    lead_upload_max_rows: int = 5000

    # Grounded scorecard: the policy brochure lives in pdf-service (hybrid BM25 + embedding + reranker index)
    pdf_service_url: str = "http://127.0.0.1:8002"
    pdf_search_timeout: float = 90.0   # the first search after pdf-service starts waits for its models
    # Scoring searches the brochure in hybrid mode (BM25 + embeddings + reranker) within this many seconds per
    # call; past it (a CPU-only or memory-starved machine) the rest use the same index's BM25 keyword mode.
    pdf_hybrid_budget: float = 60.0
    pdf_search_mode: str = "hybrid"     # hybrid | dense | keyword, for scoring
    chat_search_mode: str = "keyword"   # the live customer's brochure notes: a turn cannot wait for the reranker
    min_learner_words: int = 100       # a call shorter than this (learner words only) is not scored
    max_claims: int = 8                # learner sentences checked against the documents per call
    score_budget: float = 230.0        # the whole scorecard, so it returns inside the gateway's 300 s
    score_timeout: float = 180.0       # one grading call on a small local model with passages in the prompt
    score_num_ctx: int = 8192          # passages + transcript overflow Ollama's 4k default context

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
