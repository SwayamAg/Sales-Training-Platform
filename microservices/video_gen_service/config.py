"""Configuration for video-gen-service (port 8004). Variables use the VIDEO_ prefix."""
from pathlib import Path
from typing import List
from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
SERVICE_DIR = Path(__file__).resolve().parent


class Settings(BaseSettings):
    # VIDEO_* variables configure this service; the Ollama settings also accept the
    # monolith's TRAINING_* names so one .env serves every service.
    """Settings for this service, read from environment variables and the shared .env file at the project root."""
    model_config = SettingsConfigDict(env_file=PROJECT_ROOT / ".env", env_prefix="VIDEO_", extra="ignore")

    service_name: str = "video-gen-service"
    port: int = 8004
    host: str = "127.0.0.1"

    project_root: Path = PROJECT_ROOT
    db_path: Path = SERVICE_DIR / "data" / "video_service.db"
    # New renders go to OUTPUT/ (next to uploads/), the folder the monolith serves at /generated, so
    # previews play in the current UI. Older renders stay in generated/ and are still served (media_dirs).
    generated_dir: Path = PROJECT_ROOT / "OUTPUT"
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
    # A full scene plan from the local model takes about 2 minutes on this Mac (129 s measured,
    # 14 Dec 2026); 120 s timed out and every video fell back to the template writer
    llm_timeout: float = 420.0
    ollama_mode: str = Field("local", validation_alias=AliasChoices("VIDEO_OLLAMA_MODE", "TRAINING_OLLAMA_MODE"))
    ollama_model: str = Field("llama3.2", validation_alias=AliasChoices("VIDEO_OLLAMA_MODEL", "TRAINING_OLLAMA_MODEL"))
    local_ollama_endpoint: str = Field(
        "http://127.0.0.1:11434/api/chat",
        validation_alias=AliasChoices("VIDEO_LOCAL_OLLAMA_ENDPOINT", "TRAINING_LOCAL_OLLAMA_ENDPOINT"))
    ollama_endpoint: str = Field(
        "https://api.ollama.com/v1/chat/completions",
        validation_alias=AliasChoices("VIDEO_OLLAMA_ENDPOINT", "TRAINING_OLLAMA_ENDPOINT"))
    ollama_api_key: str = Field("", validation_alias=AliasChoices("VIDEO_OLLAMA_API_KEY", "TRAINING_OLLAMA_API_KEY"))

    # ── Script engine: PDF -> course plan -> video.json + audio.json per video (Video_Gen.md) ──
    scripts_dir: Path = PROJECT_ROOT / "OUTPUT" / "scripts"
    catalogue_path: Path = SERVICE_DIR / "catalogue.json"
    # One LLM per agent role. provider: ollama | openai (any OpenAI-compatible chat endpoint) | anthropic.
    # Empty model/endpoint/key fall back to the shared Ollama settings above (provider ollama) or the
    # provider's default. Keys are read from .env, e.g. VIDEO_SCRIPT_API_KEY.
    planner_provider: str = "ollama"
    planner_model: str = ""
    planner_endpoint: str = ""
    planner_api_key: str = ""
    script_provider: str = "ollama"
    script_model: str = ""
    script_endpoint: str = ""
    script_api_key: str = ""
    reviewer_provider: str = "ollama"
    reviewer_model: str = ""
    reviewer_endpoint: str = ""
    reviewer_api_key: str = ""
    llm_effort: str = "high"  # anthropic only: low | medium | high | xhigh | max
    llm_max_tokens: int = 32000
    # Local Ollama context window: the floor for every agent call. Each call is sized to its prompt plus
    # room for the answer (agent_llm.context_for), up to ollama_max_ctx. A fixed 8192 cut the script
    # agent's answer off mid-JSON (prompt ~5k tokens + answer ~5k), so every script fell back to the template.
    ollama_num_ctx: int = 8192
    ollama_max_ctx: int = 32768
    # Tokens kept free for each role's answer: a plan, a scene plan (~5k tokens for 7 scenes), a review
    planner_answer_tokens: int = 6000
    script_answer_tokens: int = 7000
    reviewer_answer_tokens: int = 2500
    # The planner reads up to planner_max_chars of the document and answers with a long JSON plan; in 8k
    # tokens the plan was cut off mid-way (invalid JSON), so every course fell back to the template planner
    planner_num_ctx: int = 16384
    planner_max_chars: int = 30000  # document text in the planner prompt: every chunk is included, trimmed to fit
    # Course shape and pacing
    max_modules: int = 4
    max_videos_per_module: int = 3
    max_videos: int = 10
    remedial_videos: int = 2  # of max_videos, kept for remedial videos on topics easy to get wrong
    # A lesson, not a brochure summary: room to explain why, walk an example and recap (was 30-120 s)
    min_video_seconds: int = 60
    max_video_seconds: int = 180
    default_video_seconds: int = 90
    words_per_second: float = 2.5  # the narrator's planned pace ('moderate')
    min_scene_seconds: float = 3.0
    # Captions burned in by ffmpeg, one or two lines at a time, timed to the voice (captions.py).
    # The size is in pixels on a 1080p frame; it scales with the video's height.
    captions: bool = True
    caption_font_size: int = 54
    # Review loop limits (step 7) and concurrency
    review_rounds: int = 3  # script attempts per video, counting the first
    replan_rounds: int = 1  # course-check re-plans per course
    script_concurrency: int = 1  # one local model: two scripts at once only made each slower than the timeout
    allow_illustrative_figures: bool = True  # worked examples with made-up amounts, if framed as examples (To decide 13)
    # The renderer for now: the vector animation engine (Remotion) draws video.json into an MP4
    anim_engine_dir: Path = PROJECT_ROOT / "vector-anim-engine" / "vector-anim-engine"

    # ── Narration + presenter for script renders (presenter/, narration.py) ──
    narrate_scripts: bool = True  # off: script renders stay silent, with captions only
    # auto: ElevenLabs is the only voice whenever a key is set (VIDEO_ or TRAINING_ELEVENLABS_API_KEY,
    # re-read from the environment and .env on every job); with no key the free tts_engines narrate.
    # off: never call ElevenLabs.
    elevenlabs: str = "auto"
    elevenlabs_voice_id: str = ""  # empty: a female (preferably Indian-accent) voice from the account
    elevenlabs_model_id: str = "eleven_multilingual_v2"
    narrator_voice: str = "indian"  # voice key for the free engines (tts.py)
    presenter: bool = True  # the lip-synced presenter in the corner
    presenter_dir: Path = SERVICE_DIR / "presenter" / "assets" / "default"
    presenter_width_percent: float = 18.0  # of the video's width; the height follows the artwork
    presenter_margin_right_percent: float = 2.0
    presenter_margin_bottom_percent: float = 0.0  # 0: the presenter stands on the bottom edge
    rhubarb_path: str = ""  # empty: <repo>/tools/Rhubarb-Lip-Sync-*/rhubarb(.exe), then PATH
    rhubarb_recognizer: str = "pocketSphinx"  # or 'phonetic' (language-independent)

    @property
    def media_dirs(self) -> List[Path]:
        """Where a rendered MP4 is looked up: the output folder first, then the older generated/ beside it."""
        legacy = Path(self.generated_dir).parent / "generated"
        return [Path(self.generated_dir)] if legacy == Path(self.generated_dir) else [Path(self.generated_dir), legacy]

    def init_dirs(self):
        """Create the folders this service writes to, if they do not exist yet."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.generated_dir.mkdir(parents=True, exist_ok=True)


settings = Settings()
settings.init_dirs()
