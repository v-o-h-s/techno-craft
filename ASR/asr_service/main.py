"""HTTP API for same-machine or container-to-container transcription."""

from contextlib import asynccontextmanager
import logging
import os
from pathlib import Path
from threading import Lock
from typing import Literal

import numpy as np

from fastapi import FastAPI, HTTPException, Request
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile

from .audio import InvalidAudio, SAMPLE_RATE, decode_audio
from .engine import LANGUAGES, Transcriber


MODEL_DIR = Path(os.getenv("ASR_MODEL_DIR", str(Path(__file__).resolve().parents[1] / "model")))
MAX_BYTES = int(os.getenv("ASR_MAX_UPLOAD_MB", "50")) * (1024 * 1024)
MAX_SECONDS = int(os.getenv("ASR_MAX_SECONDS", "600"))
INFERENCE_LOCK = Lock()
log = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(app):
    device = os.getenv("ASR_DEVICE", "auto").lower()
    if device not in {"auto", "cpu", "cuda"}:
        raise ValueError("ASR_DEVICE must be auto, cpu, or cuda.")
    log.info("Loading ASR checkpoint from %s", MODEL_DIR)
    app.state.engine = await run_in_threadpool(Transcriber, MODEL_DIR, device)
    if app.state.engine.device == "cuda":
        log.info("Warming up CUDA inference")
        await run_in_threadpool(app.state.engine.warm_up, SAMPLE_RATE)
    log.info("ASR ready on %s", app.state.engine.device)
    yield


app = FastAPI(title="Sonelgaz ASR", lifespan=lifespan)


@app.get("/health")
def health(request: Request):
    engine = request.app.state.engine
    result = {"ready": True, "device": engine.device}
    if engine.device == "cuda":
        result["cuda_memory_allocated_bytes"] = engine.torch.cuda.memory_allocated()
    return result


@app.post("/transcribe", openapi_extra={"requestBody": {"required": True, "content": {
    "multipart/form-data": {"schema": {"type": "object", "required": ["file"],
        "properties": {"file": {"type": "string", "format": "binary"}}}},
    "application/octet-stream": {"schema": {"type": "string", "format": "binary"}},
}}})
async def transcribe(request: Request, language: str = "ar", punctuation: bool = True, chunk_seconds: int = 0,
                     channel_roles: Literal["none", "agent_left", "caller_left"] = "none"):
    if chunk_seconds != 0 and not 4 <= chunk_seconds <= 30:
        raise HTTPException(422, "Chunk length must be 0 or between 4 and 30 seconds.")
    language = language.strip().lower()
    if language not in LANGUAGES:
        raise HTTPException(422, f"Unsupported language. Choose from: {', '.join(sorted(LANGUAGES))}.")
    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if content_type == "multipart/form-data":
        try:
            length = int(request.headers.get("content-length", "0"))
        except ValueError:
            raise HTTPException(400, "Invalid Content-Length.") from None
        if length <= 0:
            raise HTTPException(411, "Multipart uploads require Content-Length.")
        if length > MAX_BYTES + 64 * 1024:
            raise HTTPException(413, "Upload is too large.")
        async with request.form(max_files=1, max_fields=0) as form:
            file = form.get("file")
            if not isinstance(file, UploadFile):
                raise HTTPException(400, "Include one audio file in the multipart field 'file'.")
            data = await file.read(MAX_BYTES + 1)
    else:
        data = bytearray()
        async for chunk in request.stream():
            if len(data) + len(chunk) > MAX_BYTES:
                raise HTTPException(413, "Upload is too large.")
            data.extend(chunk)
    if not data:
        raise HTTPException(400, "Audio upload is empty.")
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "Upload is too large.")

    def infer():
        samples = decode_audio(data, MAX_SECONDS, stereo=channel_roles != "none")
        engine = request.app.state.engine
        stereo = samples.ndim == 2
        if chunk_seconds or stereo:
            segments = []
            position = 0
            window = SAMPLE_RATE // 10
            while position < len(samples):
                stop = min(position + (chunk_seconds or 12) * SAMPLE_RATE, len(samples))
                if stop < len(samples):
                    search_start = stop - min(SAMPLE_RATE * 2, (stop - position) // 4)
                    stop = min(range(search_start, stop, window),
                               key=lambda i: float((samples[i:i + window] ** 2).mean())) + window // 2
                audio = samples[position:stop]
                tracks = ((audio, "unknown"),)
                if stereo:
                    roles = ("agent", "customer") if channel_roles == "agent_left" else ("customer", "agent")
                    tracks = tuple((audio[:, i], role) for i, role in enumerate(roles))
                for track, speaker in tracks:
                    start, end = position, stop
                    if stereo:
                        quiet = max(0.001, float(np.max(np.abs(track))) * 0.01)
                        activity = [i for i in range(0, len(track), window)
                                    if float(np.mean(track[i:i + window] ** 2)) >= quiet ** 2]
                        if not activity:
                            continue
                        start += max(0, activity[0] - window)
                        end = position + min(len(track), activity[-1] + 2 * window)
                    with INFERENCE_LOCK:
                        text = engine.transcribe(track[start-position:end-position], language=language,
                                                 punctuation=punctuation, sampling_rate=SAMPLE_RATE).strip()
                    if text:
                        segments.append({"start": start / SAMPLE_RATE, "end": end / SAMPLE_RATE,
                                         "text": text, "speaker": speaker, "timing": "chunk"})
                position = stop
            segments.sort(key=lambda row: row["start"])
            transcript = " ".join(row["text"] for row in segments)
        else:
            segments = None
            with INFERENCE_LOCK:
                transcript = engine.transcribe(samples, language=language, punctuation=punctuation,
                                               sampling_rate=SAMPLE_RATE)
        return {
            "transcript": transcript,
            "segments": segments,
            "language": language,
            "duration_seconds": round(len(samples) / SAMPLE_RATE, 3),
        }

    try:
        return await run_in_threadpool(infer)
    except InvalidAudio as exc:
        raise HTTPException(422, str(exc)) from exc
