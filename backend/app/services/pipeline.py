"""Call processing: storage -> STT -> Gemma analysis -> DB, one worker per call."""

import logging
import re
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from app.config import get_settings
from app.services import analysis_policy, model_gateway, review
from app.db import download_audio, get_db
from app.services import analyzer, embeddings, indexer, webhooks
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
    call = db.table("calls").select("*").eq("id", call_id).single().execute().data
    company = companies.get_company(call.get("company_id"))
    preset = model_gateway.active(company)
    policy = analysis_policy.load(company)
    prior_review = (call.get("analysis") or {}).get("review")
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
    try:
        stt = get_stt(None if preset.asr_engine == "configured" else preset.asr_engine).transcribe(audio, call["filename"], call["mime_type"] or "audio/mpeg", call["duration_sec"], company)
    except STTError as e:
        return fail(str(e))
    if not stt["text"].strip() or not stt["segments"]:
        return fail("No speech could be recognised in this recording.")

    segments = stt["segments"]
    transcription = {
        "status": "analyzing", "transcript": stt["text"],
        "stt_engine": stt["engine"], "stt_confidence": stt["confidence"],
    }
    if stt.get("duration") is not None:
        transcription["duration_sec"] = stt["duration"]
    db.table("calls").update(transcription).eq("id", call_id).execute()

    timing = {str(i): seg.get("timing", "estimated") for i, seg in enumerate(segments)}
    provenance = {"segment_timing": timing}
    if stt.get("translation_status"):
        provenance["asr_translation"] = {"status": stt["translation_status"],
                                         "language": stt.get("translation_language")}
    if prior_review:
        provenance["review"] = prior_review
    try:
        a = (analyzer.analyze_call(segments, company, preset, native_asr=stt.get("native_asr", False), policy=policy) if preset.task("analysis").enabled is not False else {})
    except analyzer.AnalysisError as e:
        _save_segments(call_id, segments, [], policy)
        db.table("calls").update({"analysis": provenance}).eq("id", call_id).execute()
        return fail(f"Transcribed, but analysis failed: {e}")

    seg_meta = a.pop("segments", []) or []
    transcript = stt["text"]
    a.update(provenance)
    if seg_meta:
        corrected_segments, changed = _apply_asr_corrections(segments, seg_meta)
        if changed:
            a["asr_correction"] = {
                "model": model_gateway.model_name("cleanup", preset.task("cleanup")),
                "original_transcript": transcript,
                "corrected_segments": changed,
            }
            segments = corrected_segments
            transcript = "\n".join(segment["text"] for segment in segments)
    a["findings"] = review.validate_findings(a.get("findings"), segments,
                                               (*review.FINDINGS, *(a.get("finding_labels") or {})))
    analysis_policy.mask_generated(a, policy)
    _save_segments(call_id, segments, seg_meta, policy)
    db.table("calls").update(
        {
            "status": "done",
            "error": None,
            "transcript": transcript,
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
            "analysis_model": a.get("analysis_model_used"),
            "processing_ms": int((time.monotonic() - started) * 1000),
            "processed_at": now_iso(),
        }
    ).eq("id", call_id).execute()

    # The call is done either way; the assistant just can't search it by meaning until reindexed.
    if embeddings.enabled():
        try:
            indexer.index_call(call_id)
        except Exception:
            log.exception("indexing call %s for the assistant failed", call_id)


def _apply_asr_corrections(segments: list[dict], meta: list[dict]) -> tuple[list[dict], int]:
    by_index = {}
    index_counts = Counter()
    for entry in meta:
        if isinstance(entry, dict) and type(entry.get("idx")) is int:
            index = entry["idx"]
            index_counts[index] += 1
            by_index[index] = entry.get("corrected_text")

    corrected = []
    changed = 0
    for index, segment in enumerate(segments):
        original = segment["text"]
        candidate = by_index.get(index)
        if isinstance(candidate, str) and index_counts[index] == 1:
            candidate = candidate.strip()
            max_delta = max(8, len(original) // 4)
            if (
                candidate and candidate != original and "\n" not in candidate and "\r" not in candidate
                and abs(len(candidate) - len(original)) <= max_delta
                and re.findall(r"\d+", candidate) == re.findall(r"\d+", original)
            ):
                corrected.append({**segment, "text": candidate})
                changed += 1
                continue
        corrected.append(segment)
    return corrected, changed


def _save_segments(call_id: str, segments: list[dict], meta: list[dict], policy: analysis_policy.Policy) -> None:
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
                "translation_en": m.get("translation_en", seg.get("translation_en")),
            }
        )
    analysis_policy.mask_generated({"segments": rows}, policy)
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
