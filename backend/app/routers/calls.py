import os
import uuid

from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from fastapi.responses import Response

from app.config import get_settings
from app.db import download_audio, get_db
from app.security import CurrentMember
from app.services import audio, exporters, preprocess
from app.services.pipeline import submit_calls

router = APIRouter(prefix="/api/calls", tags=["calls"])

LIST_COLUMNS = (
    "id, filename, status, error, duration_sec, dominant_language, sentiment, "
    "purpose, intent, summary, created_at, processed_at, external_id, source"
)


def _owned_call(call_id: str, user: dict) -> dict:
    rows = get_db().table("calls").select("*").eq("id", call_id).eq("company_id", user["company_id"]).limit(1).execute().data
    if not rows:
        raise HTTPException(404, "Call not found")
    return rows[0]


def _segments(call_id: str) -> list[dict]:
    return get_db().table("segments").select("*").eq("call_id", call_id).order("idx").execute().data


def _safe(q: str) -> str:
    return q.replace(",", " ").replace("(", " ").replace(")", " ").strip()


def _transcript_hits(company_id: str, q: str) -> dict[str, list[dict]]:
    """Transcript lines matching q (original text or English translation), grouped by call."""
    safe = _safe(q)
    rows = (
        get_db().table("segments")
        .select("call_id, idx, speaker, start_sec, text, translation_en, calls!inner(company_id)")
        .eq("calls.company_id", company_id)
        .or_(f"text.ilike.%{safe}%,translation_en.ilike.%{safe}%")
        .order("call_id").order("idx")
        .limit(2000)
        .execute().data
    )
    hits: dict[str, list[dict]] = {}
    for r in rows:
        r.pop("calls", None)
        hits.setdefault(r.pop("call_id"), []).append(r)
    return hits


def _filtered(user: dict, columns: str, q, sentiment, purpose, intent, hits: dict | None = None):
    query = get_db().table("calls").select(columns).eq("company_id", user["company_id"])
    if sentiment:
        query = query.eq("sentiment", sentiment)
    if purpose:
        query = query.eq("purpose", purpose)
    if intent:
        query = query.eq("intent", intent)
    if q:
        safe = _safe(q)
        ids = ",".join(list(hits or {})[:300])
        query = query.or_(
            f"filename.ilike.%{safe}%,transcript.ilike.%{safe}%,summary.ilike.%{safe}%"
            + (f",id.in.({ids})" if ids else "")
        )
    return query.order("created_at", desc=True)


def store_audio(company_id: str, user_id: str, filename: str | None, content_type: str | None,
                data: bytes, duration: float | None, **extra) -> dict:
    """Uploads the recording to storage and returns the calls row to insert."""
    call_id = str(uuid.uuid4())
    ext = os.path.splitext(filename or "")[1].lower()
    mime = audio.MIME.get(ext, content_type or "application/octet-stream")
    path = f"{company_id}/{call_id}{ext}"
    get_db().storage.from_(get_settings().audio_bucket).upload(path, data, {"content-type": mime})
    return {
        "id": call_id,
        "user_id": user_id,
        "company_id": company_id,
        "filename": filename,
        "storage_path": path,
        "mime_type": mime,
        "size_bytes": len(data),
        "duration_sec": duration,
        **extra,
    }


@router.post("")
async def upload_calls(files: list[UploadFile] = File(...), user: dict = CurrentMember):
    """Each uploaded recording becomes an independent call, processed in the background."""
    s = get_settings()
    db = get_db()
    if len(files) > s.max_files_per_upload:
        raise HTTPException(413, f"Upload at most {s.max_files_per_upload} files at a time.")
    max_file = s.max_upload_mb * 1024 * 1024
    budget = s.max_upload_total_mb * 1024 * 1024
    accepted, rejected = [], []
    for f in files:
        data = await audio.read_capped(f, max_file)
        if data is None:
            rejected.append({"filename": f.filename, "error": f"File is larger than {s.max_upload_mb} MB."})
            continue
        budget -= len(data)
        if budget < 0:
            raise HTTPException(413, f"One upload can total at most {s.max_upload_total_mb} MB of audio.")
        err, duration = audio.validate(f.filename or "audio", data, max_file)
        if err:
            rejected.append({"filename": f.filename, "error": err})
            continue
        accepted.append((f, data, duration))
    if not accepted:
        raise HTTPException(400, {"message": "None of the files can be processed.", "rejected": rejected})

    rows = [store_audio(user["company_id"], user["id"], f.filename, f.content_type, data, duration) for f, data, duration in accepted]
    db.table("calls").insert(rows).execute()
    call_ids = [r["id"] for r in rows]
    submit_calls(call_ids)
    return {"call_ids": call_ids, "accepted": len(call_ids), "rejected": rejected}


@router.get("")
def list_calls(
    user: dict = CurrentMember,
    q: str | None = None,
    sentiment: str | None = None,
    purpose: str | None = None,
    intent: str | None = None,
    limit: int = Query(100, le=500),
):
    """With q, each call also carries `matches`: up to 3 transcript lines containing it."""
    hits = _transcript_hits(user["company_id"], q) if q and _safe(q) else {}
    calls = _filtered(user, LIST_COLUMNS, q, sentiment, purpose, intent, hits).limit(limit).execute().data
    if q:
        for c in calls:
            c["matches"] = hits.get(c["id"], [])[:3]
            c["match_count"] = len(hits.get(c["id"], []))
    return calls


@router.get("/export")
def export_calls(
    user: dict = CurrentMember,
    q: str | None = None,
    sentiment: str | None = None,
    purpose: str | None = None,
    intent: str | None = None,
):
    """CSV of the calls matching the same filters as the list, one row per call."""
    hits = _transcript_hits(user["company_id"], q) if q and _safe(q) else {}
    calls = _filtered(user, "*", q, sentiment, purpose, intent, hits).limit(5000).execute().data
    return Response(exporters.calls_csv(calls), media_type="text/csv; charset=utf-8",
                    headers=exporters.disposition("spectral-calls.csv"))


@router.get("/{call_id}")
def get_call(call_id: str, user: dict = CurrentMember):
    call = _owned_call(call_id, user)
    call["segments"] = _segments(call_id)
    return call


@router.get("/{call_id}/audio")
def audio_url(call_id: str, user: dict = CurrentMember):
    call = _owned_call(call_id, user)
    signed = get_db().storage.from_(get_settings().audio_bucket).create_signed_url(call["storage_path"], 3600)
    return {"url": signed.get("signedURL") or signed.get("signedUrl"), "mime_type": call["mime_type"]}


@router.get("/{call_id}/chunks")
def list_chunks(call_id: str, user: dict = CurrentMember):
    """The speech chunks preprocessing cut the call into, with what it measured."""
    call = _owned_call(call_id, user)
    rows = (get_db().table("call_chunks").select("idx, start_sec, end_sec, speech_sec, text")
            .eq("call_id", call_id).order("idx").execute().data)
    return {"preprocessing": call.get("preprocessing"), "chunks": rows}


@router.get("/{call_id}/chunks/{idx}/audio")
def chunk_audio(call_id: str, idx: int, user: dict = CurrentMember):
    """One chunk's cleaned audio (16 kHz mono WAV), exactly what a chunked STT engine receives."""
    call = _owned_call(call_id, user)
    rows = get_db().table("call_chunks").select("start_sec, end_sec").eq("call_id", call_id).eq("idx", idx).limit(1).execute().data
    stats = call.get("preprocessing") or {}
    if not rows or "clipped_pct" not in stats:
        raise HTTPException(404, "Chunk not found")
    # Rebuilt from the measurement rather than read back, so a stored string never reaches ffmpeg.
    filters = preprocess.filter_chain(float(stats["clipped_pct"]))
    data = download_audio(call["storage_path"])
    try:
        wav = preprocess.clean_slice(data, float(rows[0]["start_sec"]), float(rows[0]["end_sec"]), filters,
                                     float(stats.get("gain_db") or 0))
    except preprocess.PreprocessError as e:
        raise HTTPException(422, str(e))
    base = call["filename"].rsplit(".", 1)[0]
    return Response(wav, media_type="audio/wav", headers=exporters.disposition(f"{base}-chunk-{idx:03d}.wav"))


@router.post("/{call_id}/retry")
def retry_call(call_id: str, user: dict = CurrentMember):
    call = _owned_call(call_id, user)
    if call["status"] not in ("failed", "done"):
        raise HTTPException(409, "This call is still being processed.")
    get_db().table("calls").update({"status": "queued", "error": None}).eq("id", call_id).execute()
    submit_calls([call_id])
    return {"ok": True}


@router.delete("/{call_id}")
def delete_call(call_id: str, user: dict = CurrentMember):
    call = _owned_call(call_id, user)
    db = get_db()
    if call["storage_path"]:
        db.storage.from_(get_settings().audio_bucket).remove([call["storage_path"]])
    db.table("calls").delete().eq("id", call_id).execute()
    return {"ok": True}


@router.get("/{call_id}/export")
def export_call(call_id: str, format: str = Query("txt", pattern="^(txt|srt|json|csv)$"), user: dict = CurrentMember):
    call = _owned_call(call_id, user)
    segs = _segments(call_id)
    base = call["filename"].rsplit(".", 1)[0]
    if format == "srt":
        body, mt = exporters.call_srt(segs), "application/x-subrip"
    elif format == "json":
        body, mt = exporters.call_json(call, segs), "application/json"
    elif format == "csv":
        body, mt = exporters.segments_csv(segs), "text/csv; charset=utf-8"
    else:
        body, mt = exporters.call_txt(call, segs), "text/plain; charset=utf-8"
    return Response(body, media_type=mt, headers=exporters.disposition(f"{base}.{format}"))
