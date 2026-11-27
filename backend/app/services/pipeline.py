"""Call processing: storage → clean + chunk → STT → Gemini analysis → DB, one worker per call."""

import logging
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from app.config import get_settings
from app.db import download_audio, get_db
from app.services import analyzer, preprocess, webhooks
from app.services import company as companies
from app.services.stt import STTError, get_stt

log = logging.getLogger("spectral.pipeline")
_executor = ThreadPoolExecutor(max_workers=get_settings().worker_concurrency, thread_name_prefix="spectral")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def submit_calls(call_ids: list[str]) -> None:
    for cid in call_ids:
        _executor.submit(_run, cid)


def _run(call_id: str) -> None:
    try:
        process_call(call_id)
    except Exception:
        log.exception("call worker crashed")
        get_db().table("calls").update(
            {"status": "failed", "error": "Unexpected processing error.", "processed_at": now_iso()}
        ).eq("id", call_id).execute()
    webhooks.notify_call(call_id)


def process_call(call_id: str) -> None:
    db = get_db()
    s = get_settings()
    call = db.table("calls").select("*").eq("id", call_id).single().execute().data
    company = companies.get_company(call.get("company_id"))
    started = time.monotonic()

    def fail(msg: str) -> None:
        db.table("calls").update(
            {"status": "failed", "error": msg, "processed_at": now_iso(), "processing_ms": int((time.monotonic() - started) * 1000)}
        ).eq("id", call_id).execute()

    try:
        audio = download_audio(call["storage_path"])
    except Exception as e:
        return fail(f"Could not read the uploaded audio: {e}")

    db.table("calls").update({"status": "transcribing"}).eq("id", call_id).execute()
    engine = get_stt()
    stt_audio, stt_name, stt_mime, chunks = audio, call["filename"], call["mime_type"] or "audio/mpeg", None
    prep = _prepare(call_id, audio)
    if prep:
        if prep.stats["speech_sec"] < MIN_SPEECH_S:
            return fail("No speech was detected in this recording.")
        stt_audio, stt_name, stt_mime = prep.mp3(), "cleaned.mp3", "audio/mpeg"
        if engine.uses_chunks:
            chunks = [{**c, "audio": prep.wav(c["start"], c["end"])} for c in prep.chunks]
    try:
        stt = engine.transcribe(stt_audio, stt_name, stt_mime, call["duration_sec"], company, chunks=chunks)
    except STTError as e:
        return fail(str(e))
    if prep and stt.get("chunk_texts"):
        _save_chunks(call_id, prep.chunks, stt["chunk_texts"])
    if not stt["text"].strip() or not stt["segments"]:
        return fail("No speech could be recognised in this recording.")

    segments = stt["segments"]
    db.table("calls").update(
        {"status": "analyzing", "transcript": stt["text"], "stt_engine": stt["engine"], "stt_confidence": stt["confidence"]}
    ).eq("id", call_id).execute()

    try:
        a = analyzer.analyze_call(segments, company)
    except analyzer.AnalysisError as e:
        _save_segments(call_id, segments, [])
        return fail(f"Transcribed, but analysis failed: {e}")

    seg_meta = a.pop("segments", []) or []
    _save_segments(call_id, segments, seg_meta)
    db.table("calls").update(
        {
            "status": "done",
            "error": None,
            "dominant_language": a.get("dominant_language"),
            "language_mix": a.get("language_mix"),
            "sentiment": a.get("sentiment"),
            "sentiment_score": _clamp(a.get("sentiment_score"), -1, 1),
            "purpose": a.get("purpose"),
            "purpose_detail": a.get("purpose_detail"),
            "summary": a.get("summary"),
            "keywords": a.get("keywords") or [],
            "intent": a.get("intent"),
            "emotions": a.get("emotions"),
            "action_items": a.get("action_items") or [],
            "agent_score": _int(a.get("agent_score")),
            "analysis": a,
            "analysis_model": s.llm_model,
            "processing_ms": int((time.monotonic() - started) * 1000),
            "processed_at": now_iso(),
        }
    ).eq("id", call_id).execute()


MIN_SPEECH_S = 0.5


def _prepare(call_id: str, audio: bytes) -> preprocess.Prepared | None:
    """Cleans and chunks the recording; on failure the STT gets the original and the reason is kept on the call."""
    if not preprocess.available():
        get_db().table("calls").update({"preprocessing": {"skipped": "ffmpeg is not installed"}}).eq("id", call_id).execute()
        return None
    try:
        prep = preprocess.prepare(audio)
    except preprocess.PreprocessError as e:
        log.warning("preprocessing failed for call %s: %s", call_id, e)
        get_db().table("calls").update({"preprocessing": {"error": str(e)}}).eq("id", call_id).execute()
        return None
    get_db().table("calls").update({"preprocessing": prep.stats}).eq("id", call_id).execute()
    _save_chunks(call_id, prep.chunks)
    return prep


def _save_chunks(call_id: str, chunks: list[dict], texts: list[str] | None = None) -> None:
    rows = [
        {"call_id": call_id, "idx": c["idx"], "start_sec": c["start"], "end_sec": c["end"], "speech_sec": c["speech_sec"],
         "text": texts[i] if texts and i < len(texts) else None}
        for i, c in enumerate(chunks)
    ]
    db = get_db()
    db.table("call_chunks").delete().eq("call_id", call_id).execute()
    if rows:
        db.table("call_chunks").insert(rows).execute()


def _save_segments(call_id: str, segments: list[dict], meta: list[dict]) -> None:
    by_idx = {m.get("idx"): m for m in meta if isinstance(m, dict)}
    rows = []
    for i, seg in enumerate(segments):
        m = by_idx.get(i) or (meta[i] if i < len(meta) and isinstance(meta[i], dict) else {})
        rows.append(
            {
                "call_id": call_id,
                "idx": i,
                "speaker": seg.get("speaker") or "unknown",
                "start_sec": seg.get("start"),
                "end_sec": seg.get("end"),
                "text": seg["text"],
                "language": m.get("language"),
                "sentiment": m.get("sentiment"),
                "translation_en": m.get("translation_en"),
            }
        )
    db = get_db()
    db.table("segments").delete().eq("call_id", call_id).execute()
    if rows:
        db.table("segments").insert(rows).execute()


def _clamp(v, lo, hi):
    try:
        return max(lo, min(hi, float(v)))
    except (TypeError, ValueError):
        return None


def _int(v):
    try:
        return int(round(float(v)))
    except (TypeError, ValueError):
        return None
