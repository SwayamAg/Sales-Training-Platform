"""Slide images for each scene (same look as the monolith's backend/video.py previews)."""
import re
import textwrap
from pathlib import Path
from typing import List

from PIL import Image, ImageDraw, ImageFont


def _font(size: int):
    """Return a TrueType font of the given size, or Pillow's default font if none is installed."""
    for name in ["arial.ttf", "segoeui.ttf", "calibri.ttf", "DejaVuSans.ttf"]:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _clean(text: str) -> str:
    """Collapse whitespace and trim the text."""
    return re.sub(r"\s+", " ", str(text or "")).strip()


def _fit(text: str, limit: int) -> str:
    """Shorten text to the limit, ending with ... if it was cut."""
    text = _clean(text)
    return text if len(text) <= limit else f"{text[:limit - 1]}..."


def pointers(text: str) -> List[str]:
    """Up to five bullet points from a voiceover: its sentences, or clauses if it is one long sentence."""
    clean = _clean(text)
    points = [s.strip(" ;.") for s in re.split(r"(?<=[.;:])\s+", clean) if len(s.strip()) > 18]
    if len(points) < 2:
        points = [c.strip() for c in re.split(r"(?<=[,;])\s+", clean) if len(c.strip()) > 18]
    return points[:5]


def draw_frame(path: Path, title: str, scene: dict, index: int, total: int) -> Path:
    #SAM
    """Draw one 1280x720 slide for a scene of a simple package and save it to path."""
    palette = scene.get("palette") or {}
    bg = palette.get("bg", "#071a33")
    accent = palette.get("accent", "#005ea8")
    image = Image.new("RGB", (1280, 720), bg)
    draw = ImageDraw.Draw(image)
    title_font, heading_font, body_font, small_font = _font(44), _font(36), _font(26), _font(22)

    draw.rounded_rectangle((64, 54, 1216, 666), radius=34, fill="#ffffff")
    draw.rectangle((64, 54, 1216, 180), fill=accent)
    draw.text((98, 90), f"Key Points  ·  {index} / {total}", font=small_font, fill="#ffe7a3")
    draw.text((98, 118), _fit(title, 56), font=title_font, fill="#ffffff")
    draw.text((98, 210), _fit(scene.get("title", "Training moment"), 60), font=heading_font, fill="#101828")

    y = 280
    for point in pointers(scene.get("voiceover", "")):
        draw.text((108, y), "•", font=body_font, fill=accent)
        for line in textwrap.wrap(point, width=68)[:2]:
            draw.text((142, y), line, font=body_font, fill="#344054")
            y += 34
        y += 8
        if y > 600:
            break
    draw.rectangle((64, 640, 1216, 666), fill=accent)
    draw.text((98, 646), "Canara HSBC Life Insurance — Sales Training", font=small_font, fill="#ffffff")
    image.save(path)
    return path
