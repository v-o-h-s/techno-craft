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
from app.services import company as companies, model_gateway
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
    `segments` ([{start, end, text, speaker?}]) and `confidence`.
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
        for segment in segments:
            segment.setdefault("timing", "provider" if supplied else "estimated")
        for seg in segments:
            seg.setdefault("speaker", "unknown")
        return {"text": text, "segments": segments, "confidence": data.get("confidence"),
                "engine": data.get("model", self.name), "duration": duration}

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
            r = httpx.post(url, files={"file": (filename, audio, mime_type)}, timeout=s.stt_timeout_s)
            r.raise_for_status()
            return r.json()
        except (httpx.HTTPError, ValueError) as e:
            raise STTError(f"ASR service error: {e}") from e


OPENROUTER_PROMPT = """You are a speech-to-text engine for the call center of %(company)s.
The audio is a phone call between a call-center agent and a customer, in %(languages)s,
often mixed within the same sentence.

Transcribe it verbatim, word by word, in the language each word was actually spoken in:
- Arabic and Darija words in Arabic script; French words in Latin script with French spelling
  and accents; English words in Latin script. Kabyle/Tamazight in Latin script.
- Code-switching happens INSIDE sentences: write each word in its own language, even mid-phrase.
  Never transliterate French into Arabic letters (write "la facture", not "لا فاكتير") and never
  write Darija in Latin letters (write "راني", not "rani").
- Do not translate, correct grammar, normalise dialect to MSA, or summarise. Keep fillers
  ("euh", "ايه", "واش") and repetitions.
- Numbers: write them as digits.
- Write only what is audible in THIS recording; if you are unsure of a word, transcribe
  what you hear rather than a plausible guess.
- Split into turns; label each turn "agent" or "customer" (the agent answers the call / speaks for %(name)s).
- Give approximate start and end times in seconds.
- If a passage is inaudible write [inaudible]. Never invent speech that is not in the audio.

Return ONLY JSON, no markdown:
{"segments": [{"speaker": "agent"|"customer", "start": 0.0, "end": 2.4, "text": "..."}],
 "confidence": 0.0-1.0}   // your estimate of transcription reliability"""

AUDIO_FORMATS = {"audio/mpeg": "mp3", "audio/wav": "wav", "audio/ogg": "ogg", "audio/flac": "flac",
                 "audio/mp4": "m4a", "audio/aac": "aac", "audio/webm": "webm", "audio/amr": "amr", "audio/3gpp": "3gp"}


class OpenRouterSTT:
    """Gemini via OpenRouter, which accepts audio input (base64). It hears the whole call at once,
    which is how it keeps agent and customer apart."""

    def transcribe(self, audio: bytes, filename: str, mime_type: str, duration: float | None,
                   company: dict | None = None) -> dict:
        import base64

        from app.services.analyzer import AnalysisError, _parse_json

        s = get_settings()
        fmt = AUDIO_FORMATS.get(mime_type) or filename.rsplit(".", 1)[-1].lower()
        # Speech is ~3 words/s; JSON + timestamps roughly triples the tokens. Capping
        # by duration stops a looping model from burning the whole output budget.
        max_tokens = min(8192, 600 + int((duration or 120) * 20))
        body = {
            "model": s.openrouter_stt_model,
            "temperature": 0,
            "max_tokens": max_tokens,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": OPENROUTER_PROMPT % {
                            "company": companies.describe(company),
                            "name": companies.name(company),
                            "languages": companies.languages(company),
                        }},
                        {"type": "input_audio", "input_audio": {"data": base64.b64encode(audio).decode(), "format": fmt}},
                    ],
                }
            ],
        }
        try:
            r = httpx.post(
                f"{s.openrouter_base_url}/chat/completions",
                json=body,
                headers={"Authorization": f"Bearer {s.openrouter_api_key}"},
                timeout=s.stt_timeout_s,
            )
        except httpx.HTTPError as e:
            raise STTError(f"Could not reach the speech model: {type(e).__name__}") from e
        if r.status_code >= 400:
            try:
                detail = r.json().get("error", {}).get("message", "")
            except ValueError:
                detail = r.text
            raise STTError(f"Speech model error (HTTP {r.status_code}): {' '.join(str(detail).split())[:160]}")
        try:
            data = _parse_json(r.json()["choices"][0]["message"]["content"] or "")
        except (AnalysisError, KeyError, IndexError, ValueError) as e:
            raise STTError(f"Speech model returned an unreadable transcript: {e}") from e

        segments = [
            {
                "speaker": seg.get("speaker") if seg.get("speaker") in ("agent", "customer") else "unknown",
                "start": _num(seg.get("start")),
                "end": _num(seg.get("end")),
                "text": str(seg.get("text", "")).strip(),
            }
            for seg in data.get("segments") or []
            if str(seg.get("text", "")).strip()
        ]
        conf = _num(data.get("confidence"))
        return {
            "text": "\n".join(f"{seg['speaker'].capitalize()}: {seg['text']}" for seg in segments),
            "segments": segments,
            "confidence": max(0.0, min(1.0, conf)) if conf is not None else None,
            "engine": s.openrouter_stt_model,
        }


def _num(v) -> float | None:
    try:
        return round(float(v), 2)
    except (TypeError, ValueError):
        return None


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


def get_stt(provider=None) -> STTEngine:
    provider = provider or get_settings().stt_provider
    if provider == "http":
        return HttpSTT()
    if provider == "openrouter":
        return OpenRouterSTT()
    return MockSTT()
