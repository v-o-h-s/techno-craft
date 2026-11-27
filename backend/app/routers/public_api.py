"""Public API for a company's own systems, authenticated with an API key.

A telephony system drops recordings into POST /v1/calls; results come back by
webhook (call.completed / call.failed) or by polling the GET endpoints.
"""

import uuid
from datetime import datetime

from fastapi import APIRouter, File, Form, HTTPException, Query, Response, UploadFile
from postgrest.exceptions import APIError

from app.config import get_settings
from app.db import get_db
from app.routers.calls import store_audio
from app.security import ApiClient
from app.services import audio, exporters
from app.services import company as companies
from app.services.pipeline import submit_calls
from app.services.public import CALL_COLUMNS, call_resource, transcript_resource

router = APIRouter(prefix="/v1", tags=["Public API"])

STATUSES = "^(queued|transcribing|analyzing|done|failed)$"


def _company(client: dict) -> dict | None:
    return companies.get_company(client["company_id"])


def _by_external_id(company_id: str, external_id: str) -> dict | None:
    rows = (
        get_db().table("calls").select(CALL_COLUMNS)
        .eq("company_id", company_id).eq("external_id", external_id).limit(1).execute().data
    )
    return rows[0] if rows else None


def _owned(call_id: str, client: dict) -> dict:
    try:
        uuid.UUID(call_id)
    except ValueError:
        raise HTTPException(404, "Call not found")
    rows = (
        get_db().table("calls").select(CALL_COLUMNS)
        .eq("id", call_id).eq("company_id", client["company_id"]).limit(1).execute().data
    )
    if not rows:
        raise HTTPException(404, "Call not found")
    return rows[0]


@router.post("/calls", status_code=202)
async def create_call(
    response: Response,
    file: UploadFile = File(..., description="The call recording (mp3, wav, m4a, ogg, opus, flac, aac, webm, amr, 3gp, wma, mp4)."),
    external_id: str | None = Form(None, max_length=200, description="Your own call ID. Sending the same ID again returns the existing call."),
    client: dict = ApiClient,
):
    """Queue one recording for transcription and analysis."""
    external_id = (external_id or "").strip() or None
    if external_id and (existing := _by_external_id(client["company_id"], external_id)):
        response.status_code = 200
        return {**call_resource(existing, _company(client)), "duplicate": True}

    s = get_settings()
    max_file = s.max_upload_mb * 1024 * 1024
    data = await audio.read_capped(file, max_file)
    if data is None:
        raise HTTPException(413, f"File is larger than {s.max_upload_mb} MB.")
    err, duration = audio.validate(file.filename or "audio", data, max_file)
    if err:
        raise HTTPException(422, err)

    row = store_audio(
        client["company_id"], client["user_id"], file.filename or "recording", file.content_type, data, duration,
        external_id=external_id, source="api",
    )
    db = get_db()
    try:
        db.table("calls").insert(row).execute()
    except APIError as e:
        db.storage.from_(s.audio_bucket).remove([row["storage_path"]])
        # Two requests raced with the same external_id: the other one won.
        if e.code == "23505" and external_id and (existing := _by_external_id(client["company_id"], external_id)):
            response.status_code = 200
            return {**call_resource(existing, _company(client)), "duplicate": True}
        raise
    submit_calls([row["id"]])
    created = db.table("calls").select(CALL_COLUMNS).eq("id", row["id"]).single().execute().data
    return {**call_resource(created, _company(client)), "duplicate": False}


@router.get("/calls")
def list_calls(
    client: dict = ApiClient,
    since: datetime | None = Query(None, description="Only calls that finished (done or failed) after this time, oldest first. Pass the previous page's next_since to sync."),
    status: str | None = Query(None, pattern=STATUSES),
    external_id: str | None = None,
    limit: int = Query(50, ge=1, le=100),
):
    """Without `since`: newest calls first. With `since`: finished calls in completion order, for incremental sync."""
    query = get_db().table("calls").select(CALL_COLUMNS).eq("company_id", client["company_id"])
    if status:
        query = query.eq("status", status)
    if external_id:
        query = query.eq("external_id", external_id)
    if since:
        query = query.gt("processed_at", since.isoformat()).order("processed_at")
    else:
        query = query.order("created_at", desc=True)
    rows = query.limit(limit + 1).execute().data
    page = rows[:limit]
    company = _company(client)
    return {
        "object": "list",
        "data": [call_resource(c, company) for c in page],
        "has_more": len(rows) > limit,
        "next_since": page[-1]["processed_at"] if since and page else None,
    }


@router.get("/calls/{call_id}")
def get_call(call_id: str, client: dict = ApiClient):
    """Status and, once done, the full analysis of one call."""
    return call_resource(_owned(call_id, client), _company(client))


@router.get("/calls/{call_id}/transcript")
def get_transcript(call_id: str, format: str = Query("json", pattern="^(json|txt|srt)$"), client: dict = ApiClient):
    """Speaker-labelled segments with timestamps and English translation."""
    call = _owned(call_id, client)
    if call["status"] != "done":
        raise HTTPException(409, f"The transcript is not ready yet (status: {call['status']}).")
    segs = get_db().table("segments").select("*").eq("call_id", call_id).order("idx").execute().data
    if format == "srt":
        return Response(exporters.call_srt(segs), media_type="application/x-subrip")
    if format == "txt":
        return Response(exporters.call_txt(call, segs), media_type="text/plain; charset=utf-8")
    return transcript_resource(call, segs)
