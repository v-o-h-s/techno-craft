from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response

from app.config import get_settings
from app.db import get_db
from app.security import CurrentUser
from app.services import exporters
from app.services.pipeline import submit_batch

router = APIRouter(prefix="/api/calls", tags=["calls"])


def _owned_call(call_id: str, user: dict) -> dict:
    rows = get_db().table("calls").select("*").eq("id", call_id).eq("user_id", user["id"]).limit(1).execute().data
    if not rows:
        raise HTTPException(404, "Call not found")
    return rows[0]


def _segments(call_id: str) -> list[dict]:
    return get_db().table("segments").select("*").eq("call_id", call_id).order("idx").execute().data


@router.get("")
def list_calls(
    user: dict = CurrentUser,
    q: str | None = None,
    sentiment: str | None = None,
    purpose: str | None = None,
    urgency: str | None = None,
    batch_id: str | None = None,
    limit: int = Query(100, le=500),
):
    query = (
        get_db()
        .table("calls")
        .select("id, batch_id, filename, status, duration_sec, dominant_language, sentiment, satisfaction_score, "
                "purpose, urgency, resolution, summary, created_at, batches(name)")
        .eq("user_id", user["id"])
    )
    if sentiment:
        query = query.eq("sentiment", sentiment)
    if purpose:
        query = query.eq("purpose", purpose)
    if urgency:
        query = query.eq("urgency", urgency)
    if batch_id:
        query = query.eq("batch_id", batch_id)
    if q:
        safe = q.replace(",", " ").replace("(", " ").replace(")", " ")
        query = query.or_(f"filename.ilike.%{safe}%,transcript.ilike.%{safe}%,summary.ilike.%{safe}%")
    return query.order("created_at", desc=True).limit(limit).execute().data


@router.get("/{call_id}")
def get_call(call_id: str, user: dict = CurrentUser):
    call = _owned_call(call_id, user)
    call["segments"] = _segments(call_id)
    batch = get_db().table("batches").select("id, name").eq("id", call["batch_id"]).single().execute().data
    call["batch"] = batch
    return call


@router.get("/{call_id}/audio")
def audio_url(call_id: str, user: dict = CurrentUser):
    call = _owned_call(call_id, user)
    signed = get_db().storage.from_(get_settings().audio_bucket).create_signed_url(call["storage_path"], 3600)
    return {"url": signed.get("signedURL") or signed.get("signedUrl"), "mime_type": call["mime_type"]}


@router.post("/{call_id}/retry")
def retry_call(call_id: str, user: dict = CurrentUser):
    call = _owned_call(call_id, user)
    if call["status"] not in ("failed", "done"):
        raise HTTPException(409, "This call is still being processed.")
    db = get_db()
    db.table("calls").update({"status": "queued", "error": None}).eq("id", call_id).execute()
    batch = db.table("batches").select("processed_files, failed_files").eq("id", call["batch_id"]).single().execute().data
    db.table("batches").update(
        {
            "processed_files": max(0, batch["processed_files"] - 1),
            "failed_files": max(0, batch["failed_files"] - (1 if call["status"] == "failed" else 0)),
        }
    ).eq("id", call["batch_id"]).execute()
    submit_batch(call["batch_id"], [call_id])
    return {"ok": True}


@router.get("/{call_id}/export")
def export_call(call_id: str, format: str = Query("txt", pattern="^(txt|srt|json|csv)$"), user: dict = CurrentUser):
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
