"""Batch processing: storage → STT → Gemini analysis → DB, one worker per call."""

import io
import logging
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from mutagen import File as MutagenFile

from app.config import get_settings
from app.db import get_db
from app.services import analyzer
from app.services.stt import STTError, get_stt

log = logging.getLogger("spectral.pipeline")
_executor = ThreadPoolExecutor(max_workers=get_settings().worker_concurrency, thread_name_prefix="spectral")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def audio_duration(audio: bytes) -> float | None:
    """Reads the container header only; the audio itself is never modified."""
    try:
        f = MutagenFile(io.BytesIO(audio))
        return round(float(f.info.length), 2) if f and f.info else None
    except Exception:
        return None


def submit_batch(batch_id: str, call_ids: list[str]) -> None:
    get_db().table("batches").update({"status": "processing"}).eq("id", batch_id).execute()
    futures = [_executor.submit(process_call, cid) for cid in call_ids]
    _executor.submit(_finalize_when_done, batch_id, futures)


def _finalize_when_done(batch_id: str, futures) -> None:
    for f in futures:
        try:
            f.result()
        except Exception:
            log.exception("call worker crashed")
    finalize_batch(batch_id)


def process_call(call_id: str) -> None:
    db = get_db()
    s = get_settings()
    call = db.table("calls").select("*").eq("id", call_id).single().execute().data
    started = time.monotonic()

    def fail(msg: str) -> None:
        db.table("calls").update(
            {"status": "failed", "error": msg, "processed_at": now_iso(), "processing_ms": int((time.monotonic() - started) * 1000)}
        ).eq("id", call_id).execute()
        _bump(call["batch_id"], failed=True)

    try:
        audio = db.storage.from_(s.audio_bucket).download(call["storage_path"])
    except Exception as e:
        return fail(f"Could not read the uploaded audio: {e}")

    db.table("calls").update({"status": "transcribing"}).eq("id", call_id).execute()
    try:
        stt = get_stt().transcribe(audio, call["filename"], call["mime_type"] or "audio/mpeg", call["duration_sec"])
    except STTError as e:
        return fail(str(e))
    if not stt["text"].strip() or not stt["segments"]:
        return fail("No speech could be recognised in this recording.")

    segments = stt["segments"]
    db.table("calls").update(
        {"status": "analyzing", "transcript": stt["text"], "stt_engine": stt["engine"], "stt_confidence": stt["confidence"]}
    ).eq("id", call_id).execute()

    try:
        a = analyzer.analyze_call(segments)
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
            "satisfaction": a.get("satisfaction"),
            "satisfaction_score": _int(a.get("satisfaction_score")),
            "purpose": a.get("purpose"),
            "purpose_detail": a.get("purpose_detail"),
            "summary": a.get("summary"),
            "keywords": a.get("keywords") or [],
            "urgency": a.get("urgency"),
            "resolution": a.get("resolution"),
            "emotions": a.get("emotions"),
            "action_items": a.get("action_items") or [],
            "agent_score": _int(a.get("agent_score")),
            "analysis": a,
            "analysis_model": s.llm_model,
            "processing_ms": int((time.monotonic() - started) * 1000),
            "processed_at": now_iso(),
        }
    ).eq("id", call_id).execute()
    _bump(call["batch_id"], failed=False)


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


def _bump(batch_id: str, failed: bool) -> None:
    get_db().rpc("bump_batch_progress", {"p_batch_id": batch_id, "p_failed": failed}).execute()


def finalize_batch(batch_id: str) -> None:
    db = get_db()
    calls = db.table("calls").select("*").eq("batch_id", batch_id).execute().data
    done = [c for c in calls if c["status"] == "done"]
    failed = [c for c in calls if c["status"] == "failed"]
    status = "completed" if not failed else ("failed" if not done else "partial")
    insights = None
    if done:
        stats = batch_stats(done)
        try:
            insights = {"stats": stats, **analyzer.analyze_batch(stats, done)}
        except analyzer.AnalysisError as e:
            insights = {"stats": stats, "error": str(e)}
    db.table("batches").update(
        {
            "status": status,
            "processed_files": len(done) + len(failed),
            "failed_files": len(failed),
            "insights": insights,
            "completed_at": now_iso(),
        }
    ).eq("id", batch_id).execute()


def batch_stats(calls: list[dict]) -> dict:
    n = len(calls)
    sat = [c["satisfaction_score"] for c in calls if c.get("satisfaction_score") is not None]
    return {
        "calls": n,
        "avg_satisfaction": round(sum(sat) / len(sat), 1) if sat else None,
        "sentiment": dict(Counter(c.get("sentiment") for c in calls)),
        "purpose": dict(Counter(c.get("purpose") for c in calls).most_common()),
        "urgency": dict(Counter(c.get("urgency") for c in calls)),
        "resolution": dict(Counter(c.get("resolution") for c in calls)),
        "language": dict(Counter(c.get("dominant_language") for c in calls)),
    }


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
