"""Request and response models for video-gen-service."""
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field

OUTPUT_NAME = r"^[A-Za-z0-9][A-Za-z0-9._-]{0,120}\.mp4$"


class Scene(BaseModel):
    """One scene of a simple video package."""
    model_config = ConfigDict(extra="allow")
    title: str = ""
    voiceover: str = Field("", max_length=4000)
    visual: str = ""
    palette: Optional[Dict[str, str]] = None


class VideoPackage(BaseModel):
    """The monolith's 'training_video_package_v1' body; unknown fields are kept as-is."""
    model_config = ConfigDict(extra="allow")
    title: str = "Training Video"
    voice: str = "default"
    scenes: List[Scene] = Field(min_length=1, max_length=30)


class RenderRequest(BaseModel):
    """Request body for rendering a video package."""
    package: VideoPackage
    # With an asset id and no name, the file is asset-{id}-preview.mp4: the URL the monolith already stores
    asset_id: Optional[int] = None
    output_name: Optional[str] = Field(None, pattern=OUTPUT_NAME)


class RenderScriptRequest(BaseModel):
    """A script's video.json, drawn by the vector animation engine (the renderer for now)."""
    video_spec: Dict[str, Any]
    asset_id: Optional[int] = None
    output_name: Optional[str] = Field(None, pattern=OUTPUT_NAME)
    narrator_voice: Optional[str] = Field(None, max_length=60)  # e.g. "indian" or "default"; None = the service default


class RenderAccepted(BaseModel):
    """The answer to a render request: the job and where to watch for it."""
    job_id: str
    status: str
    status_url: str
    output_name: str
    video_url: str
    reused_existing_job: bool = False


class Job(BaseModel):
    """A render job and its progress or result."""
    id: str
    status: Literal["queued", "running", "succeeded", "failed", "cancelled"]
    asset_id: Optional[int] = None
    output_name: str
    progress: Dict[str, Any]
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    attempts: int
    created_at: str
    started_at: Optional[str] = None
    finished_at: Optional[str] = None


class ScriptRequest(BaseModel):
    """Request body for writing a video script about a topic from a document."""
    document_id: str
    topic: str = Field(min_length=3, max_length=200)
    instructions: str = Field("", max_length=1000)
    voice: str = "indian"
    channel: str = "All"
    policy_title: Optional[str] = None
    # auto: LLM first, grounded template if it is down or invents figures; llm: 503 if down; template: offline only
    engine: Literal["auto", "llm", "template"] = "auto"
    render: bool = False
    asset_id: Optional[int] = None


class ScriptResponse(BaseModel):
    """A written video script, with the engine used and any warnings."""
    document_id: str
    engine_used: str
    warnings: List[str]
    module: Dict[str, Any]
    trainer_script: str
    package: Dict[str, Any]
    render: Optional[RenderAccepted] = None


class LegacyRerenderRequest(BaseModel):
    """Which old monolith videos to render again."""
    asset_ids: List[int] = []
    only_missing: bool = True
    dry_run: bool = False


class LegacyRerenderResponse(BaseModel):
    """What a legacy re-render queued and skipped."""
    source: str
    scanned: int
    queued: List[Dict[str, Any]]
    skipped_existing: List[int]
    invalid: List[int]
    dry_run: bool


class HealthResponse(BaseModel):
    """Health check: ffmpeg, voices, the worker and the job counts."""
    service: str
    status: str
    ffmpeg_available: bool
    tts_engines: List[str]
    worker_running: bool
    jobs: Dict[str, int]
    pdf_service_reachable: bool
    llm_enabled: bool
    agents: Dict[str, str] = {}  # the model each agent role uses


class CourseRequest(BaseModel):
    """Plan a video course for a pdf-service document and write video.json + audio.json for every video."""
    document_id: str
    policy_id: Optional[int] = None
    policy_title: Optional[str] = None
    channel: str = "All"
    # auto (default): models first, offline template if a model is unavailable; template: offline only (tests, demos)
    engine: Literal["auto", "llm", "template"] = "auto"
    plan_only: bool = False  # stop after planning; POST /courses/{id}/scripts to continue
    max_videos: Optional[int] = Field(None, ge=1, le=20)
    focus: str = Field("", max_length=1500)  # the admin's topic and instructions for the planner
