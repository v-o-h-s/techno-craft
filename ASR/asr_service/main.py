"""HTTP API for same-machine or container-to-container transcription."""

from contextlib import asynccontextmanager
import logging
import os
from pathlib import Path
from threading import Lock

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
async def transcribe(request: Request, language: str = "ar", punctuation: bool = True):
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
        samples = decode_audio(data, MAX_SECONDS)
        with INFERENCE_LOCK:
            transcript = request.app.state.engine.transcribe(
                samples, language=language, punctuation=punctuation, sampling_rate=SAMPLE_RATE,
            )
        return {
            "transcript": transcript,
            "language": language,
            "duration_seconds": round(len(samples) / SAMPLE_RATE, 3),
        }

    try:
        return await run_in_threadpool(infer)
    except InvalidAudio as exc:
        raise HTTPException(422, str(exc)) from exc
