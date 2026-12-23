"""Burned-in captions: the narration shown as large subtitles, one or two lines at a time, timed to the voice.

The engine used to draw the whole scene's narration in one small box (up to 300 characters at 32px),
which was hard to read and was switched off whenever the video had a voice. These captions are drawn
by ffmpeg (libass) after the scene is rendered, so they never move the scene's own elements:

  - each spoken clip is split at sentence ends into captions of at most two short lines
  - a caption is on screen for its share of the clip's speech time (by length), so it follows the voice
  - the box sits at the bottom, centred in the space left of the presenter, in large type"""
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Tuple

Cue = Tuple[float, float, str]  # (start seconds, end seconds, text with \N between lines)

FONT = "Arial"


def _lines(words: List[str], width: int) -> List[str]:
    """Words packed greedily into lines of at most `width` characters (a longer word gets its own line)."""
    lines: List[str] = []
    for word in words:
        if lines and len(lines[-1]) + 1 + len(word) <= width:
            lines[-1] += " " + word
        else:
            lines.append(word)
    return lines


def _balanced(lines: List[str], width: int) -> List[str]:
    """The same words in the same number of lines, wrapped at the narrowest width that still fits them,
    so a caption reads "Guaranteed Sum Assured / of ten lakh rupees." and not "... ten lakh / rupees."."""
    if len(lines) < 2:
        return lines
    words = " ".join(lines).split()
    for w in range(max(len(word) for word in words), width + 1):
        packed = _lines(words, w)
        if len(packed) <= len(lines):
            return packed
    return lines


def chunks(text: str, line_chars: int = 44, max_lines: int = 2) -> List[str]:
    """The text as captions of at most `max_lines` lines of `line_chars` characters, never joining two
    sentences into one caption, and never leaving one short word alone on a last line."""
    out: List[str] = []
    # a sentence ends at . ! or ? followed by a space, or by a closing quote or bracket and then a space
    for sentence in re.split(r"(?<=[.!?])\s+|(?<=[.!?]['\"\u2019\u201d)])\s+", re.sub(r"\s+", " ", text or "").strip()):
        lines = _lines(sentence.split(), line_chars)
        groups = [lines[i:i + max_lines] for i in range(0, len(lines), max_lines)]
        if len(groups) > 1 and len(groups[-1]) == 1 and len(groups[-1][0]) < line_chars // 3:
            # a stub like "family." on its own: re-pack the last two captions' words more evenly
            words = " ".join(groups[-2] + groups[-1]).split()
            half = (len(words) + 1) // 2
            groups[-2:] = [_lines(words[:half], line_chars), _lines(words[half:], line_chars)]
        out += ["\\N".join(_balanced(g, line_chars)) for g in groups if g]
    return [c for c in out if c.strip()]


def cues(clips: Iterable[Dict[str, Any]], lead: float = 0.0, line_chars: int = 44) -> List[Cue]: #SAM
    """Caption cues for narration clips ({text, start, seconds}): each clip's speech time is shared out
    among its captions by their length. Clips with no speech get no captions."""
    out: List[Cue] = []
    for clip in clips:
        seconds = float(clip.get("seconds") or 0)
        if seconds <= 0 or not (clip.get("text") or "").strip():
            continue
        parts = chunks(clip["text"], line_chars)
        total = sum(len(p) for p in parts) or 1
        t = float(clip.get("start") or 0) + lead
        for p in parts:
            share = seconds * len(p) / total
            out.append((round(t, 3), round(t + share, 3), p))
            t += share
    return out


def _clock(seconds: float) -> str:
    """Format seconds as an ASS subtitle time (h:mm:ss.cc)."""
    cs = int(round(max(0.0, seconds) * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def _escape(text: str) -> str:
    # ASS reads { } as override tags; the \N line breaks are ours and stay
    """Make text safe for an ASS file: braces would be read as style tags."""
    return text.replace("{", "(").replace("}", ")")


def write_ass(cue_list: List[Cue], path: Path, width: int = 1920, height: int = 1080, font_size: int = 54,
              clear_right: int = 0) -> Path:
    """An ASS subtitle file for the cues: white text on a dark, slightly see-through box at the bottom,
    centred in the width left of `clear_right` pixels (the presenter's corner)."""
    side = round(width * 0.07)
    margin_v = round(height * 0.035)
    header = (
        "[Script Info]\nScriptType: v4.00+\nWrapStyle: 2\nScaledBorderAndShadow: yes\n"
        f"PlayResX: {width}\nPlayResY: {height}\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
        "MarginR, MarginV, Encoding\n"
        # BorderStyle 3 draws an opaque box behind each line; Outline is the box's padding.
        # Colours are &HAABBGGRR: navy #0F1A2E at about 20% transparency
        f"Style: Caption,{FONT},{font_size},&H00FFFFFF,&H00FFFFFF,&H332E1A0F,&H332E1A0F,-1,0,0,0,100,100,0,0,3,"
        f"{max(8, font_size // 4)},0,2,{side},{side + clear_right},{margin_v},1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
    events = "".join(f"Dialogue: 0,{_clock(a)},{_clock(b)},Caption,,0,0,0,,{_escape(text)}\n" for a, b, text in cue_list)
    path = Path(path)
    path.write_text(header + events, encoding="utf-8")
    return path


def line_chars_for(width: int, font_size: int, clear_right: int) -> int:
    """How many characters fit on one caption line: the free width over an average bold glyph (0.56 em)."""
    free = width - 2 * round(width * 0.07) - clear_right - 2 * max(8, font_size // 4)
    return max(20, int(free / (font_size * 0.56)))
