import os
import uuid
from datetime import datetime

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import Response

from app.config import get_settings
from app.db import get_db
from app.security import CurrentUser
from app.services import exporters
from app.services.pipeline import audio_duration, submit_batch

router = APIRouter(prefix="/api/batches", tags=["batches"])

ALLOWED_EXT = {".mp3", ".wav", ".m4a", ".ogg", ".opus", ".flac", ".aac", ".webm", ".amr", ".3gp", ".wma", ".mp4"}
# Containers mutagen can't read headers for; accepted on extension alone.
UNPARSEABLE_OK = {".webm", ".amr", ".3gp"}
MIME = {".mp3": "audio/mpeg", ".wav": "audio/wav", ".m4a": "audio/mp4", ".ogg": "audio/ogg", ".opus": "audio/ogg",
        ".flac": "audio/flac", ".aac": "audio/aac", ".webm": "audio/webm", ".amr": "audio/amr", ".3gp": "audio/3gpp",
        ".wma": "audio/x-ms-wma", ".mp4": "audio/mp4"}


def _owned_batch(batch_id: str, user: dict) -> dict:
    rows = get_db().table("batches").select("*").eq("id", batch_id).eq("user_id", user["id"]).limit(1).execute().data
    if not rows:
        raise HTTPException(404, "Batch not found")
    return rows[0]


def _validate(name: str, data: bytes, max_bytes: int) -> tuple[str | None, float | None]:
    ext = os.path.splitext(name)[1].lower()
    if ext not in ALLOWED_EXT:
        return f"Unsupported format '{ext or 'none'}'. Use MP3, WAV, M4A, OGG, FLAC, AAC, WEBM or AMR.", None
    if not data:
        return "The file is empty.", None
    if len(data) > max_bytes:
        return f"File is larger than {max_bytes // (1024 * 1024)} MB.", None
    duration = audio_duration(data)
    if duration is None and ext not in UNPARSEABLE_OK:
        return "The file could not be read as audio (corrupted or mislabelled).", None
    if duration is not None and duration < 1:
        return "Recording is shorter than one second.", duration
    return None, duration


@router.post("")
async def create_batch(
    files: list[UploadFile] = File(...),
    name: str | None = Form(default=None),
    user: dict = CurrentUser,
):
    s = get_settings()
    db = get_db()
    batch_id = str(uuid.uuid4())
    accepted, rejected = [], []
    for f in files:
        data = await f.read()
        err, duration = _validate(f.filename or "audio", data, s.max_upload_mb * 1024 * 1024)
        if err:
            rejected.append({"filename": f.filename, "error": err})
            continue
        accepted.append((f, data, duration))
    if not accepted:
        raise HTTPException(400, {"message": "None of the files can be processed.", "rejected": rejected})

    db.table("batches").insert(
        {
            "id": batch_id,
            "user_id": user["id"],
            "name": (name or "").strip() or f"Batch {datetime.now().strftime('%d %b %Y, %H:%M')}",
            "total_files": len(accepted),
        }
    ).execute()

    call_ids, rows = [], []
    for f, data, duration in accepted:
        call_id = str(uuid.uuid4())
        ext = os.path.splitext(f.filename or "")[1].lower()
        mime = MIME.get(ext, f.content_type or "application/octet-stream")
        path = f"{user['id']}/{batch_id}/{call_id}{ext}"
        db.storage.from_(s.audio_bucket).upload(path, data, {"content-type": mime})
        call_ids.append(call_id)
        rows.append(
            {
                "id": call_id,
                "batch_id": batch_id,
                "user_id": user["id"],
                "filename": f.filename,
                "storage_path": path,
                "mime_type": mime,
                "size_bytes": len(data),
                "duration_sec": duration,
            }
        )
    db.table("calls").insert(rows).execute()
    submit_batch(batch_id, call_ids)
    return {"batch_id": batch_id, "accepted": len(call_ids), "rejected": rejected}


@router.get("")
def list_batches(user: dict = CurrentUser, limit: int = Query(50, le=200)):
    batches = (
        get_db().table("batches").select("*").eq("user_id", user["id"]).order("created_at", desc=True).limit(limit).execute().data
    )
    if not batches:
        return []
    calls = (
        get_db()
        .table("calls")
        .select("batch_id, duration_sec, sentiment, satisfaction_score, purpose")
        .in_("batch_id", [b["id"] for b in batches])
        .execute()
        .data
    )
    for b in batches:
        mine = [c for c in calls if c["batch_id"] == b["id"]]
        sat = [c["satisfaction_score"] for c in mine if c["satisfaction_score"] is not None]
        b["total_duration_sec"] = sum(float(c["duration_sec"] or 0) for c in mine)
        b["avg_satisfaction"] = round(sum(sat) / len(sat), 1) if sat else None
        b["negative"] = sum(1 for c in mine if c["sentiment"] == "negative")
        b.pop("insights", None)
    return batches


@router.get("/{batch_id}")
def get_batch(batch_id: str, user: dict = CurrentUser):
    batch = _owned_batch(batch_id, user)
    batch["calls"] = (
        get_db()
        .table("calls")
        .select("id, filename, status, error, duration_sec, size_bytes, dominant_language, sentiment, sentiment_score, "
                "satisfaction, satisfaction_score, purpose, purpose_detail, summary, urgency, resolution, agent_score, "
                "keywords, processing_ms, created_at, processed_at")
        .eq("batch_id", batch_id)
        .order("created_at")
        .order("filename")
        .execute()
        .data
    )
    return batch


@router.delete("/{batch_id}")
def delete_batch(batch_id: str, user: dict = CurrentUser):
    _owned_batch(batch_id, user)
    db = get_db()
    paths = [c["storage_path"] for c in db.table("calls").select("storage_path").eq("batch_id", batch_id).execute().data if c["storage_path"]]
    if paths:
        db.storage.from_(get_settings().audio_bucket).remove(paths)
    db.table("batches").delete().eq("id", batch_id).execute()
    return {"ok": True}


@router.get("/{batch_id}/export")
def export_batch(batch_id: str, format: str = Query("csv", pattern="^(csv|json)$"), user: dict = CurrentUser):
    batch = _owned_batch(batch_id, user)
    calls = get_db().table("calls").select("*").eq("batch_id", batch_id).order("created_at").execute().data
    slug = "".join(ch if ch.isalnum() else "-" for ch in batch["name"]).strip("-").lower()[:40] or "batch"
    if format == "json":
        import json

        body = json.dumps({"batch": batch, "calls": calls}, ensure_ascii=False, indent=2, default=str)
        return Response(body, media_type="application/json",
                        headers=exporters.disposition(f"{slug}.json"))
    return Response(exporters.batch_csv(calls), media_type="text/csv; charset=utf-8",
                    headers=exporters.disposition(f"{slug}.csv"))
