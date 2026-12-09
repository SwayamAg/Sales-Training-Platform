"""The AI customer's voice from PiVo-1.4M, a 1.4M-parameter text-to-speech model that runs on the CPU.

Model files are downloaded once from Hugging Face (pinned revision, SHA-256 checked) into
data/pivo-1.4m/. PiVo speaks English from the CMU dictionary and refuses words it does not know,
so Indian names and words (Priya, lakh, Bengaluru) get a pronunciation from simple rules for
romanised Indian spelling. Anything PiVo still cannot say raises PiVoUnavailable and the caller
falls back to edge-tts.
"""
import base64
import hashlib
import logging
import re
import threading
import time
import urllib.request
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np

log = logging.getLogger(__name__)

REPO = "empero-ai/PiVo-1.4M"
REVISION = "515d84fc3420da6ae138f1b81017fcbc24d622a8"
MODEL_DIR = Path(__file__).resolve().parent / "data" / "pivo-1.4m"
FILES = {  # path in the repo -> SHA-256 (from the repo's SHA256SUMS at REVISION)
    "model_manifest.json": "ef87c62cc79119ae5e8c3068acf78bfd8a86b40767ea90e8f7515c4616f8ecbf",
    "onnx/metadata.json": "fe5a8f85f92ff402dc7c912fea68e04489badbe3b420ef691e527c56175c096a",
    "onnx/encoder.onnx": "1d483a8e23d158bc56692d9b9339015130a1db7b3341cd700595af6190a7ff34",
    "onnx/decoder.onnx": "bc46ee8d64fc400115267a2185887b72842ca318761625c248469166c9ef19ac",
    "onnx/conditioning.onnx": "b184d45ce06e6d9caec94430b6e07e5f7315ecd584c5c3980290a9b5286d2998",
    "onnx/vocoder_step.onnx": "6f8ea48ebadbc7b737e5999ce7393619d7aa33b5b643ff48c5ebbcc3bc62b611",
    "pivo/resources/cmudict.dict": "81917843c7f44ce2b094ac63873c2c7a4cf802040792c455ba3ca406891c3d22",
}
SAMPLE_RATE = 16000
GAP = np.zeros(int(0.18 * SAMPLE_RATE), dtype=np.float32)  # pause between sentences


class PiVoUnavailable(Exception):
    """PiVo cannot speak this line (model missing, unsupported text); use another voice."""


# ── Model files ──────────────────────────────────────────────────────────────
def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def ensure_model(directory: Path = MODEL_DIR, timeout: float = 60.0) -> Path:
    """Download any missing or altered model file. Raises PiVoUnavailable if that fails."""
    for rel, digest in FILES.items():
        target = directory / rel
        if target.is_file() and _sha256(target) == digest:
            continue
        url = f"https://huggingface.co/{REPO}/resolve/{REVISION}/{rel}"
        try:
            with urllib.request.urlopen(url, timeout=timeout) as response:  # fixed https URL, pinned revision
                data = response.read()
        except Exception as exc:
            raise PiVoUnavailable(f"could not download {rel}: {exc}") from exc
        if hashlib.sha256(data).hexdigest() != digest:
            raise PiVoUnavailable(f"hash mismatch for {rel}; refusing to use it")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        log.info("PiVo: downloaded %s", rel)
    return directory


# ── Pronouncing Indian words ─────────────────────────────────────────────────
FIXED = {  # common words in Indian insurance conversations that the CMU dictionary lacks
    "lakh": ["L", "AA1", "K"], "lakhs": ["L", "AA1", "K", "S"],
    "crore": ["K", "R", "AO1", "R"], "crores": ["K", "R", "AO1", "R", "Z"],
    "rs": ["R", "UW0", "P", "IY1", "Z"], "inr": ["R", "UW0", "P", "IY1", "Z"],
    "accha": ["AH0", "CH", "AA1"], "acha": ["AH0", "CH", "AA1"], "theek": ["T", "IY1", "K"],
    "bengaluru": ["B", "EH1", "NG", "G", "AH0", "L", "UW0", "R", "UW0"],
}
# Longest spellings first. Romanised Indian words are close to phonetic.
CONS = [("chh", ["CH"]), ("ksh", ["K", "SH"]), ("kh", ["K"]), ("gh", ["G"]), ("ch", ["CH"]), ("jh", ["JH"]),
        ("th", ["T"]), ("dh", ["D"]), ("ph", ["F"]), ("bh", ["B"]), ("sh", ["SH"]), ("ck", ["K"]),
        ("k", ["K"]), ("g", ["G"]), ("c", ["K"]), ("j", ["JH"]), ("t", ["T"]), ("d", ["D"]), ("p", ["P"]),
        ("b", ["B"]), ("m", ["M"]), ("n", ["N"]), ("y", ["Y"]), ("r", ["R"]), ("l", ["L"]), ("v", ["V"]),
        ("w", ["V"]), ("s", ["S"]), ("h", ["HH"]), ("f", ["F"]), ("z", ["Z"]), ("q", ["K"]), ("x", ["K", "S"])]
VOWELS = [("aa", "AA"), ("ai", "AY"), ("au", "AW"), ("ee", "IY"), ("ii", "IY"), ("oo", "UW"), ("uu", "UW"),
          ("ou", "AW"), ("ei", "EY"), ("ea", "IY"), ("a", "AH"), ("e", "EY"), ("i", "IH"), ("o", "OW"), ("u", "UH")]


def indian_phones(word: str) -> List[str]:
    """ARPAbet for a romanised Indian word, stress on the first vowel."""
    word = re.sub(r"[^a-z]", "", word.lower())
    if word in FIXED:
        return list(FIXED[word])
    out: List[str] = []
    vowels_seen = 0
    i = 0
    while i < len(word):
        for spelling, vowel in VOWELS:
            if word.startswith(spelling, i):
                if vowel == "IH" and word[i + 1:i + 2] in ("y", ""):
                    vowel = "IY"  # Priya, Ravi: the i is long before y and at the end
                if vowel == "UH" and i + 1 == len(word):
                    vowel = "UW"  # Guru
                if vowel == "AH" and vowels_seen == 0 and i + 1 < len(word):
                    vowel = "AA"  # Raj, Kavita: a stressed first a is open
                out.append(vowel + ("1" if vowels_seen == 0 else "0"))
                vowels_seen += 1
                i += len(spelling)
                break
        else:
            for spelling, phones in CONS:
                if word.startswith(spelling, i):
                    if spelling == "h" and out and out[-1][-1].isdigit():
                        phones = []  # a silent h after a vowel (Shah, Rekha already handled by kh)
                    out.extend(phones)
                    i += len(spelling)
                    break
            else:
                i += 1
    if not vowels_seen:
        raise PiVoUnavailable(f"cannot pronounce {word!r}")
    return out


# ── Text clean-up ────────────────────────────────────────────────────────────
def _rupees(match: re.Match) -> str:
    amount = match.group(1).replace(",", "")
    return f" {amount} rupees "


def clean(text: str) -> str:
    """Rewrite the parts of a customer line PiVo's English normaliser rejects."""
    text = re.sub(r"(?:₹|\bRs\.?|\bINR)\s*(\d[\d,]*(?:\.\d+)?)", _rupees, text)
    text = text.replace("₹", " rupees ").replace("/", " ").replace("@", " at ")
    text = re.sub(r"[*_#`~^|<>=\\]", " ", text)       # markdown and stray symbols
    text = re.sub(r"[^\x00-\x7F’‘“”—–…]", " ", text)  # emoji and non-Latin script
    return re.sub(r"\s+", " ", text).strip()


def sentences(text: str) -> List[str]:
    """Short clauses: PiVo caps one utterance at 30 seconds."""
    parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", text) if p.strip()]
    out = []
    for part in parts:
        while len(part) > 220:  # long sentence: break at a comma near the middle
            cut = part.rfind(",", 0, 220)
            cut = cut if cut > 40 else 220
            out.append(part[:cut + 1].strip())
            part = part[cut + 1:].strip()
        if part:
            out.append(part)
    return out


# ── Speaking ─────────────────────────────────────────────────────────────────
class _Voice:
    def __init__(self):
        self.lock = threading.Lock()
        self.model = None
        self.failed: Optional[str] = None
        self.failed_at = 0.0

    def load(self):
        if self.model is not None:
            return self.model
        if self.failed and time.monotonic() - self.failed_at < 300:  # retry a failed download after 5 minutes
            raise PiVoUnavailable(self.failed)
        try:
            from .vendor.pivo import PiVo, text as pivo_text
            directory = ensure_model()
            words = (directory / "pivo/resources/cmudict.dict")

            def lexicon(_cache={}):  # PiVo reads the dictionary from its package; ours lives with the model
                if not _cache:
                    for line in words.read_text(encoding="utf-8").splitlines():
                        parts = line.split("#", 1)[0].split()
                        if len(parts) >= 2:
                            _cache.setdefault(re.sub(r"\(\d+\)$", "", parts[0]).lower(), []).append(parts[1:])
                return _cache
            pivo_text.lexicon = lexicon
            self.model = PiVo(directory, threads=1)  # re-checks every weight file against the manifest
            self.phonemize = pivo_text.phonemize
            return self.model
        except PiVoUnavailable as exc:
            self.failed, self.failed_at = str(exc), time.monotonic()
            raise
        except Exception as exc:  # onnxruntime missing, bad files
            self.failed, self.failed_at = f"PiVo could not load: {exc}", time.monotonic()
            raise PiVoUnavailable(self.failed) from exc

    def overrides(self, line: str) -> Dict[str, List[str]]:
        unknown = self.phonemize(line, strict=False).unknown_words
        return {w: indian_phones(w) for w in set(unknown)}

    def synthesize(self, text: str, voice: str, speed: float = 1.0) -> np.ndarray:
        with self.lock:
            model = self.load()
            pieces = []
            for line in sentences(clean(text)):
                try:
                    audio = model.synthesize(line, voice=voice, speed=speed, overrides=self.overrides(line))
                except ValueError as exc:
                    raise PiVoUnavailable(str(exc)) from exc
                if audio.size:
                    pieces.extend([audio, GAP])
            if not pieces:
                raise PiVoUnavailable("nothing to say")
            return np.concatenate(pieces[:-1])


VOICE = _Voice()


def speak_wav(text: str, female: bool = True) -> str:
    """data:audio/wav;base64 URI for one customer line. Raises PiVoUnavailable."""
    from .vendor.pivo.engine import wav_bytes
    audio = VOICE.synthesize(text, "Pi" if female else "Vo", speed=1.0 if female else 1.05)
    return "data:audio/wav;base64," + base64.b64encode(wav_bytes(audio, SAMPLE_RATE)).decode()
