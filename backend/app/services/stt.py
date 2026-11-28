"""Speech-to-text engines.

Engines get the uploaded recording as is. They return a common shape so the
rest of the pipeline never cares which one ran:

    {"text": str, "segments": [{"speaker", "start", "end", "text"}],
     "confidence": float | None, "engine": str}
"""

import hashlib
import json
import os
import re
from typing import Protocol

import httpx

from app.config import get_settings
from app.services import model_gateway
from app.services.mock_transcripts import SCRIPTS

CHARS_PER_SECOND = 14


class STTError(Exception):
    pass


class STTEngine(Protocol):
    def transcribe(self, audio: bytes, filename: str, mime_type: str, duration: float | None,
                   company: dict | None = None) -> dict: ...


class MockSTT:
    """Deterministic stand-in: the same file always yields the same script."""

    name = "mock-darija-fr"

    def transcribe(self, audio: bytes, filename: str, mime_type: str, duration: float | None,
                   company: dict | None = None) -> dict:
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

    Expected contract: POST multipart `file` → JSON with `transcript` (or legacy `text`) and optionally
    `segments` ([{start, end, text, speaker?, translation_en?}]), `translation`, and `confidence`.
    """

    name = "spectral-asr"

    def transcribe(self, audio: bytes, filename: str, mime_type: str, duration: float | None,
                   company: dict | None = None) -> dict:
        preset = model_gateway.active(company)
        data = self._post(filename, audio, mime_type, preset)
        text = (data.get("transcript") or data.get("text") or "").strip()
        decoded_duration = data.get("duration_seconds")
        if isinstance(decoded_duration, (int, float)) and 0 < decoded_duration < float("inf"):
            duration = decoded_duration
        supplied = data.get("segments")
        segments = supplied or _split_sentences(text, duration)
        if supplied and all(seg.get("timing") == "estimated" and seg.get("start") is None for seg in segments):
            estimates = _time_sentences([segment["text"] for segment in segments], duration)
            for segment, estimate in zip(segments, estimates, strict=True):
                segment.update(start=estimate["start"], end=estimate["end"])
        for segment in segments:
            segment.setdefault("timing", "provider" if supplied else "estimated")
            segment.setdefault("speaker", "unknown")
        return {"text": text, "segments": segments, "confidence": data.get("confidence"),
                "engine": data.get("model", self.name), "duration": duration,
                "native_asr": "translation_status" in data or not preset.asr_translate,
                "translation": data.get("translation"),
                "translation_status": data.get("translation_status"),
                "translation_language": data.get("translation_language")}

    def _post(self, filename: str, audio: bytes, mime_type: str, preset: model_gateway.Preset) -> dict:
        s = get_settings()
        try:
            profiles = json.loads(os.getenv("SPECTRAL_ASR_PROFILES", "{}"))
            url = profiles.get(preset.checkpoint) if preset.checkpoint else s.stt_url
            if not url:
                raise STTError("The configured checkpoint endpoint is unavailable.")
            params = {"language": preset.language, "punctuation": str(preset.punctuation).lower(),
                      "chunk_seconds": preset.chunk_seconds, "channel_roles": preset.channel_roles}
            if preset.language != "ar" or not preset.punctuation or preset.chunk_seconds or preset.channel_roles != "none":
                url = str(httpx.URL(url).copy_merge_params(params))
            if not preset.asr_translate:
                url = str(httpx.URL(url).copy_merge_params({"translate": "false"}))
            r = httpx.post(url, files={"file": (filename, audio, mime_type)}, timeout=s.stt_timeout_s)
            r.raise_for_status()
            return r.json()
        except (httpx.HTTPError, ValueError) as e:
            raise STTError(f"ASR service error: {e}") from e


def _split_sentences(text: str, duration: float | None) -> list[dict]:
    parts = [p.strip() for p in re.split(r"(?<=[.!?\u061f])\s+|\n+", text) if p.strip()]
    return _time_sentences(parts, duration)


def _time_sentences(parts: list[str], duration: float | None) -> list[dict]:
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


def get_stt(provider=None) -> STTEngine:
    provider = provider or get_settings().stt_provider
    if provider == "http":
        return HttpSTT()
    return MockSTT()
