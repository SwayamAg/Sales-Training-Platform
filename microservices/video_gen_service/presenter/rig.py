"""Draws the presenter frame by frame from its sprite layers: idle sway and breathing, blinks, mouth
shapes from the lip-sync cues, and short gestures (greeting, explaining, emphasis, closing).

Everything is a pure function of time and a seed, so rendering the same job twice gives the same
frames. The motion is kept small on purpose: the presenter sits in a corner and must not pull the
eye away from the lesson."""
import bisect
import json
import math
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterator, List, Optional, Sequence, Tuple

from PIL import Image

GESTURES = ("greeting", "explaining", "emphasis", "closing")
GESTURE_SECONDS = {"greeting": 2.2, "explaining": 2.6, "emphasis": 1.0, "closing": 1.8}
BLINK_SECONDS = 0.16


@dataclass(frozen=True)
class Cue:
    """A mouth shape and when it is shown."""
    start: float
    end: float
    shape: str


@dataclass(frozen=True)
class Gesture:
    """A hand gesture and when it plays."""
    kind: str
    start: float
    seconds: float


def _ease(x: float) -> float:
    """Smoothstep easing from 0 to 1."""
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def _raise_lower(t: float, seconds: float, rise: float = 0.4, fall: float = 0.45) -> float:
    """0 (hidden) -> 1 (raised) -> 0 over a gesture of `seconds`."""
    return min(_ease(t / rise), _ease((seconds - t) / fall))


def plan_gestures(segments: Sequence[dict], emphasis_ids: Sequence[str] = ()) -> List[Gesture]:
    """One gesture near the start of each narration segment: greet on the first, close on the last,
    emphasise a scene that shows a figure, explain the rest. A segment may name its own
    ('animation': one of GESTURES, or 'idle'/'talking' for none)."""
    gestures = []
    last = len(segments) - 1
    for i, seg in enumerate(segments):
        kind = seg.get("animation")
        if kind is None:
            kind = "greeting" if i == 0 else "closing" if i == last and last > 0 else \
                "emphasis" if seg["id"] in emphasis_ids else "explaining"
        if kind not in GESTURES:
            continue
        start, end = float(seg["start"]), float(seg["start"]) + float(seg["duration"])
        seconds = min(GESTURE_SECONDS[kind], max(0.0, end - start - 0.3))
        if kind == "closing":
            start = max(start + 0.3, end - seconds - 0.4)  # nod as the last words land
        else:
            start += 0.3
        if seconds >= 0.6:
            gestures.append(Gesture(kind, round(start, 3), round(seconds, 3)))
    return gestures


def plan_blinks(total: float, seed: str) -> List[float]:
    """Blink times across the video, random but the same for the same seed."""
    rng = random.Random(f"blink:{seed}")
    times, t = [], rng.uniform(1.0, 2.5)
    while t < total:
        times.append(round(t, 3))
        t += rng.uniform(2.6, 5.4)
    return times


class Presenter:
    """Draws the presenter frame by frame from the layered images in its asset folder."""
    def __init__(self, asset_dir: Path, width: int):
        """Load presenter.json and the images, scaled to the given width."""
        self.dir = Path(asset_dir)
        manifest_file = self.dir / "presenter.json"
        if not manifest_file.is_file():
            raise FileNotFoundError(f"No presenter.json in {self.dir}")
        self.manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
        cw, ch = self.manifest["canvas"]
        self.scale = width / cw
        self.size = (int(round(width)), int(round(ch * self.scale)))
        load = self._load
        layers = self.manifest["layers"]
        self.backdrop = load(layers["backdrop"]) if layers.get("backdrop") else None
        self.body = load(layers["body"])
        self.head = load(layers["head"])
        self.eyes = {k: load(v) for k, v in self.manifest["eyes"].items()}
        self.mouths = {k: load(v) for k, v in self.manifest["mouths"].items()}
        self.mouth_map: Dict[str, str] = self.manifest.get("mouth_map", {})
        self.hands = {k: (load(v["file"]), self._pt(v["pivot"])) for k, v in self.manifest.get("hands", {}).items()}
        self.head_pivot = self._pt(self.manifest["head_pivot"])
        self._heads: Dict[Tuple[str, str], Image.Image] = {}

    def _load(self, name: str) -> Image.Image:
        """Load an image, resized to the presenter's size."""
        image = Image.open(self.dir / name).convert("RGBA")
        return image.resize(self.size, Image.LANCZOS) if image.size != self.size else image

    def _pt(self, xy) -> Tuple[float, float]:
        """Scale a point from the artwork to the frame."""
        return xy[0] * self.scale, xy[1] * self.scale

    def mouth_for(self, cue: str) -> str:
        """The mouth image for a lip-sync cue (the resting mouth if there is none)."""
        shape = self.mouth_map.get(cue, cue)
        return shape if shape in self.mouths else "X" if "X" in self.mouths else next(iter(self.mouths))

    def _head(self, eyes: str, mouth: str) -> Image.Image:
        """The head with these eyes and mouth, cached."""
        key = (eyes, mouth)
        if key not in self._heads:
            head = self.head.copy()
            head.alpha_composite(self.eyes.get(eyes, self.eyes["open"]))
            head.alpha_composite(self.mouths[mouth])
            self._heads[key] = head
        return self._heads[key]

    def frame(self, t: float, mouth: str, eyes: str, gesture: Optional[Gesture]) -> Image.Image:
        """Draw the presenter at time t, with gentle head tilt, breathing and the given gesture."""
        u = self.scale  # motion is in canvas pixels, scaled like the artwork
        tilt = 1.1 * math.sin(2 * math.pi * t / 5.3) + 0.5 * math.sin(2 * math.pi * t / 3.1 + 1.0)
        # 0..2 px down and back, never up: the body is cut off at the frame's bottom edge
        breathe = u * (1 + math.sin(2 * math.pi * t / 4.2))
        nod = 0.0
        hand: Optional[Tuple[str, float, float]] = None  # (name, raised 0..1, angle)
        if gesture:
            g = t - gesture.start
            if gesture.kind == "greeting":
                hand = ("wave", _raise_lower(g, gesture.seconds), 11 * math.sin(2 * math.pi * 2.0 * max(0.0, g - 0.35)))
                tilt += 3.0 * _raise_lower(g, gesture.seconds, 0.5, 0.6)
            elif gesture.kind == "explaining":
                hand = ("explain", _raise_lower(g, gesture.seconds, 0.45, 0.5), 5 * math.sin(2 * math.pi * 0.7 * g))
            elif gesture.kind == "emphasis":
                hand = ("explain", _raise_lower(g, gesture.seconds, 0.2, 0.3), -8 * math.sin(math.pi * min(1.0, g / 0.5)))
                nod = 9 * u * math.sin(math.pi * min(1.0, g / 0.5))
            elif gesture.kind == "closing":
                nod = 8 * u * math.sin(math.pi * min(1.0, g / 0.7))
                tilt -= 3.0 * _raise_lower(g, gesture.seconds, 0.4, 0.6)

        out = Image.new("RGBA", self.size, (0, 0, 0, 0))
        if self.backdrop:
            out.alpha_composite(self.backdrop)
        out.alpha_composite(self.body.crop((0, 0, self.size[0], self.size[1] - int(round(breathe)))), (0, int(round(breathe))))
        head = self._head(eyes, self.mouth_for(mouth)).rotate(
            tilt, resample=Image.BICUBIC, center=self.head_pivot, translate=(0, breathe * 0.6 + nod))
        out.alpha_composite(head)
        if hand and hand[0] in self.hands and hand[1] > 0.01:
            image, pivot = self.hands[hand[0]]
            drop = (1 - hand[1]) * self.size[1] * 0.55  # hidden below the bottom edge when lowered
            out.alpha_composite(image.rotate(hand[2] * hand[1], resample=Image.BICUBIC, center=pivot,
                                             translate=(0, drop + breathe)))
        return out


def frames(presenter: Presenter, duration: float, fps: int, cues: Sequence[Cue], gestures: Sequence[Gesture],
           seed: str) -> Iterator[Image.Image]:
    """Every frame of the overlay, in order: int(round(duration * fps)) of them."""
    starts = [c.start for c in cues]
    blinks = plan_blinks(duration, seed)
    gi = 0
    for n in range(int(round(duration * fps))):
        t = n / fps
        i = bisect.bisect_right(starts, t) - 1
        mouth = cues[i].shape if i >= 0 and t < cues[i].end else "X"
        b = bisect.bisect_right(blinks, t) - 1
        since = t - blinks[b] if b >= 0 else BLINK_SECONDS
        eyes = "open" if since >= BLINK_SECONDS else "closed" if 0.04 <= since < 0.12 else "half"
        while gi < len(gestures) and t >= gestures[gi].start + gestures[gi].seconds:
            gi += 1
        gesture = gestures[gi] if gi < len(gestures) and t >= gestures[gi].start else None
        yield presenter.frame(t, mouth, eyes, gesture)
