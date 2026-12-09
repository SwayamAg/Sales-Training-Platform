"""PiVo voice for the AI customer.

The rule tests need nothing. The speaking tests need the model files in data/pivo-1.4m/ and skip
without them (download once with: python -c "from microservices.roleplay_service.pivo_voice import ensure_model; ensure_model()").

    python -m pytest microservices/roleplay_service/test_pivo_voice.py
"""
import asyncio
import base64
import io
import sys
import wave
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from microservices.roleplay_service import pivo_voice, tts  # noqa: E402
from microservices.roleplay_service.pivo_voice import FILES, MODEL_DIR, PiVoUnavailable, clean, indian_phones, sentences  # noqa: E402
from microservices.roleplay_service.vendor.pivo.text import SYMBOL_TO_ID  # noqa: E402


def test_indian_words_get_valid_arpabet():
    for word in ["priya", "bengaluru", "lakh", "crore", "rajesh", "sunita", "pune", "ahmedabad", "kavita", "bhavesh", "chhaya", "ulip"]:
        phones = indian_phones(word)
        assert phones and all(p in SYMBOL_TO_ID for p in phones), word
        assert sum(p[-1] == "1" for p in phones) == 1, word  # one stressed vowel
    assert indian_phones("Priya") == ["P", "R", "IY1", "Y", "AH0"]
    assert indian_phones("lakh") == ["L", "AA1", "K"]


def test_text_is_cleaned_for_the_english_normaliser():
    assert clean("My budget is ₹3,500 a month") == "My budget is 3500 rupees a month"
    assert clean("Rs. 10,000 or INR 5000?") == "10000 rupees or 5000 rupees ?"
    assert clean("**Sure** 🙂 50/50") == "Sure 50 50"
    long = "I hear you, " * 40 + "but no."
    assert all(len(part) <= 221 for part in sentences(long))


def test_falls_back_to_edge_when_pivo_cannot_speak(monkeypatch):
    def refuse(text, female):
        raise PiVoUnavailable("not loaded")

    async def edge(text, name, timeout):
        return "data:audio/mp3;base64,EDGE"
    monkeypatch.setattr(tts, "speak_wav", refuse)
    monkeypatch.setattr(tts, "speak_edge", edge)
    assert asyncio.run(tts.speak("Hello", "en-IN-NeerjaNeural", 5)) == "data:audio/mp3;base64,EDGE"
    assert asyncio.run(tts.speak("Hello", "en-IN-NeerjaNeural", 5, engine="edge")) == "data:audio/mp3;base64,EDGE"
    assert tts.is_female("en-IN-NeerjaNeural") and not tts.is_female("en-IN-PrabhatNeural")


has_model = all((MODEL_DIR / rel).is_file() for rel in FILES)


@pytest.mark.skipif(not has_model, reason="PiVo model files not downloaded")
@pytest.mark.parametrize("female,line", [
    (True, "Hello? Who is this? I am a little busy right now."),
    (True, "My budget is about ₹3,500 a month, and I already have 10 lakh cover."),
    (True, "Hi, I am Priya Sharma from Bengaluru."),
    (False, "Why should I buy term insurance when my company already gives me group cover?"),
    (False, "At 55 with blood pressure, your company will either reject me or charge an exorbitant premium. "
            "Tell me honestly, what is the waiting period, and does the 30-day grace period apply?"),
    (True, "Theek hai, accha. If it is only 2 crore for Rs. 1,200, send me the ULIP details on WhatsApp."),
])
def test_pivo_speaks_real_customer_lines(female, line):
    uri = pivo_voice.speak_wav(line, female)
    assert uri.startswith("data:audio/wav;base64,")
    with wave.open(io.BytesIO(base64.b64decode(uri.split(",", 1)[1]))) as wav:
        assert wav.getframerate() == 16000 and wav.getnchannels() == 1
        assert wav.getnframes() / 16000 > 1.0  # real speech, not silence
