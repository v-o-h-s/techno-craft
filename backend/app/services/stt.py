"""Speech-to-text engines.

The audio is passed to the engine untouched (no preprocessing). Engines return a
common shape so the rest of the pipeline never cares which one ran:

    {"text": str, "segments": [{"speaker", "start", "end", "text"}],
     "confidence": float | None, "engine": str}
"""

import hashlib
import re
from typing import Protocol

import httpx

from app.config import get_settings
from app.services.mock_transcripts import SCRIPTS

CHARS_PER_SECOND = 14


class STTError(Exception):
    pass


class STTEngine(Protocol):
    def transcribe(self, audio: bytes, filename: str, mime_type: str, duration: float | None) -> dict: ...


class MockSTT:
    """Deterministic stand-in: the same file always yields the same script."""

    name = "mock-darija-fr"

    def transcribe(self, audio: bytes, filename: str, mime_type: str, duration: float | None) -> dict:
        digest = int(hashlib.sha256(audio).hexdigest(), 16)
        script = SCRIPTS[digest % len(SCRIPTS)]
        total_chars = sum(len(t) for _, t in script)
        span = duration if duration and duration > 5 else total_chars / CHARS_PER_SECOND
        gap = 0.35
        speech = max(span - gap * (len(script) - 1), span * 0.6)
        t = 0.0
        segments = []
        for speaker, text in script:
            d = speech * len(text) / total_chars
            segments.append({"speaker": speaker, "start": round(t, 2), "end": round(t + d, 2), "text": text})
            t += d + gap
        return {
            "text": "\n".join(f"{s['speaker'].capitalize()}: {s['text']}" for s in segments),
            "segments": segments,
            "confidence": round(0.82 + (digest % 15) / 100, 3),
            "engine": self.name,
        }


class HttpSTT:
    """Calls the team's trained ASR model running in Docker.

    Expected contract: POST multipart `file` → JSON with `text` and optionally
    `segments` ([{start, end, text, speaker?}]) and `confidence`.
    """

    name = "spectral-asr"

    def transcribe(self, audio: bytes, filename: str, mime_type: str, duration: float | None) -> dict:
        s = get_settings()
        try:
            r = httpx.post(
                s.stt_url,
                files={"file": (filename, audio, mime_type)},
                timeout=s.stt_timeout_s,
            )
            r.raise_for_status()
            data = r.json()
        except httpx.HTTPError as e:
            raise STTError(f"ASR service error: {e}") from e
        text = (data.get("text") or "").strip()
        segments = data.get("segments") or _split_sentences(text, duration)
        for seg in segments:
            seg.setdefault("speaker", "unknown")
        return {
            "text": text,
            "segments": segments,
            "confidence": data.get("confidence"),
            "engine": data.get("model", self.name),
        }


def _split_sentences(text: str, duration: float | None) -> list[dict]:
    parts = [p.strip() for p in re.split(r"(?<=[.!?؟])\s+", text) if p.strip()]
    if not parts:
        return []
    total = sum(len(p) for p in parts)
    span = duration or total / CHARS_PER_SECOND
    t, out = 0.0, []
    for p in parts:
        d = span * len(p) / total
        out.append({"speaker": "unknown", "start": round(t, 2), "end": round(t + d, 2), "text": p})
        t += d
    return out


def get_stt() -> STTEngine:
    return HttpSTT() if get_settings().stt_provider == "http" else MockSTT()
