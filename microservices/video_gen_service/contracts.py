"""The engine's two outputs per video, as typed contracts.

video.json  (VideoSpec)   - what the renderer draws and when: Sample_video.json, version 1.0
audio.json  (AudioScript) - what the narrator says, without timestamps: Sample_audio.json, version 1.0

The rendering pipeline consumes these. Their JSON Schemas are published for that team:

    python -m microservices.video_gen_service.contracts   # writes contract_schemas/*.schema.json
"""
import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field

SERVICE_DIR = Path(__file__).resolve().parent
CATALOGUE_PATH = SERVICE_DIR / "catalogue.json"
SCHEMA_DIR = SERVICE_DIR / "contract_schemas"


class _Strict(BaseModel):
    """Base model that refuses unknown fields, so a script with a typo fails validation."""
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


# ── video.json ───────────────────────────────────────────────────────────────
class Project(_Strict):
    """The video's id, title, size, frame rate and length."""
    id: str
    title: str
    width: int = 1920
    height: int = 1080
    fps: int = 30
    duration: float = Field(gt=0)


class Theme(_Strict):
    """The engine theme to draw the video with."""
    name: str


class NarrationSegment(_Strict):
    """One stretch of narration and when it plays."""
    id: str
    text: str
    start: float = Field(ge=0)
    duration: float = Field(gt=0)


class Narration(_Strict):
    """The narration segments of a video."""
    segments: List[NarrationSegment] = Field(min_length=1)


class Element(_Strict):
    """One thing drawn in a scene (text, icon, chart, character, ...)."""
    id: str
    type: str
    asset: Optional[str] = None
    icon: Optional[str] = None
    text: Optional[str] = None
    title: Optional[str] = None
    position: Optional[str] = None
    style: Optional[str] = None
    value: Optional[Union[float, int]] = None
    prefix: Optional[str] = None
    suffix: Optional[str] = None
    label: Optional[str] = None
    sublabel: Optional[str] = None
    variant: Optional[str] = None
    layer: Optional[int] = None
    width: Optional[Union[float, int]] = None
    height: Optional[Union[float, int]] = None
    size: Optional[Union[float, int]] = None
    color: Optional[str] = None
    accent: Optional[str] = None
    format: Optional[str] = None
    data: Optional[Any] = None
    items: Optional[Any] = None
    lines: Optional[Any] = None
    chartType: Optional[str] = None
    question: Optional[str] = None
    answer: Optional[str] = None


class Animation(_Strict):
    """How an element moves or changes during a scene."""
    target: str
    action: str
    start: float = Field(ge=0)
    duration: float = Field(gt=0)
    from_: Optional[Union[float, str]] = Field(None, alias="from")
    to: Optional[Union[float, str]] = None


class Scene(_Strict):
    """One scene: its length, background, transition, elements and animations."""
    id: str
    duration: float = Field(gt=0)
    background: Optional[Any] = None
    transition: Optional[Any] = None
    elements: List[Element] = Field(min_length=1)
    animations: List[Animation] = []


class VideoSpec(_Strict):
    """The full video script (video.json) the animation engine draws."""
    version: Literal["1.0"] = "1.0"
    project: Project
    theme: Theme
    assets: Dict[str, str]
    narration: Narration
    scenes: List[Scene] = Field(min_length=1)


# ── audio.json ───────────────────────────────────────────────────────────────
class Lesson(_Strict):
    """What a lesson is about, who it is for and how long it should be."""
    id: str
    title: str
    audience: str = "life_insurance_salesperson"
    language: str = "en-IN"
    target_duration: float = Field(gt=0)


class Voice(_Strict):
    """How the narration should sound."""
    language: str = "en-IN"
    style: str = "professional_friendly"
    tone: str = "conversational"
    pace: str = "moderate"


class AudioSegment(_Strict):
    """One scene's narration text, its purpose and what it points at on screen."""
    id: str
    scene_id: str
    text: str
    purpose: str
    visual_cues: List[str] = []
    estimated_duration: float = Field(gt=0)


class AudioNarration(_Strict):
    """The voice and every narration segment of a lesson."""
    voice: Voice
    segments: List[AudioSegment] = Field(min_length=1)
    total_estimated_duration: float = Field(gt=0)


class AudioScript(_Strict):
    """The full narration script (audio.json) of a lesson."""
    version: Literal["1.0"] = "1.0"
    lesson: Lesson
    narration: AudioNarration


def dump(model: BaseModel) -> Dict[str, Any]:
    """Plain JSON as the renderer expects it ('from', not 'from_'; no empty optional fields)."""
    return model.model_dump(by_alias=True, exclude_none=True)


def load_sample(path: Path) -> Dict[str, Any]:
    """A JSON file, tolerating the Markdown code fence the two sample files are wrapped in."""
    text = path.read_text(encoding="utf-8").strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    return json.loads(text)


@lru_cache(maxsize=4)
def _catalogue(path: str) -> Dict[str, Any]:
    """Read a JSON catalogue file."""
    return json.loads(Path(path).read_text(encoding="utf-8"))


def catalogue(path: Optional[Path] = None) -> Dict[str, Any]:
    """The renderer's vocabulary: assets, element types, positions, styles, animation actions, voices."""
    return _catalogue(str(path or CATALOGUE_PATH))


def write_schemas(out_dir: Path = SCHEMA_DIR) -> List[Path]:
    """Write the JSON Schemas of the video and audio scripts to out_dir; returns the files written."""
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for name, model in (("video_spec.v1", VideoSpec), ("audio_script.v1", AudioScript)):
        path = out_dir / f"{name}.schema.json"
        path.write_text(json.dumps(model.model_json_schema(by_alias=True), indent=2) + "\n", encoding="utf-8")
        written.append(path)
    return written


if __name__ == "__main__":
    for p in write_schemas():
        print(p)
