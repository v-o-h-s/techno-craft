import os
import uuid

from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from fastapi.responses import Response

from app.config import get_settings
from app.db import get_db
from app.security import CurrentMember
from app.services import analysis_policy, analyzer, audio, company, exporters, model_gateway, review
from app.services.pipeline import now_iso
from app.services.search import safe_term as _safe, transcript_hits as _transcript_hits
from app.services.pipeline import submit_calls

router = APIRouter(prefix="/api/calls", tags=["calls"])

LIST_COLUMNS = (
    "id, filename, status, error, duration_sec, dominant_language, sentiment, "
    "purpose, intent, summary, created_at, processed_at, external_id, source, "
    "summary_fr:analysis->localized->fr->>summary, summary_ar:analysis->localized->ar->>summary"
)


def _owned_call(call_id: str, user: dict) -> dict:
    rows = get_db().table("calls").select("*").eq("id", call_id).eq("company_id", user["company_id"]).limit(1).execute().data
    if not rows:
        raise HTTPException(404, "Call not found")
    return rows[0]


def _segments(call_id: str) -> list[dict]:
    return get_db().table("segments").select("*").eq("call_id", call_id).order("idx").execute().data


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


@router.get("/review")
def review_queue(user: dict = CurrentMember, offset: int = Query(0, ge=0)):
    columns = ("id,filename,status,created_at,processed_at,"
               "review:analysis->review,findings:analysis->findings,require_evidence:analysis->require_evidence")
    rows = (get_db().table("calls").select(columns).eq("company_id", user["company_id"])
            .in_("status", ["done", "failed"]).order("created_at", desc=True).order("id")
            .range(offset, offset + 49).execute().data)
    return [{**row, "reasons": review.review_reasons({**row, "analysis": row}),
             "review": {"approved_at": (row.get("review") or {}).get("approved_at")},
             "findings": None} for row in rows]


def _save_review_analysis(call, analysis):
    query = (get_db().table("calls").update({"analysis": analysis}).eq("id", call["id"])
             .eq("company_id", call["company_id"]).eq("status", call["status"]))
    old = call.get("analysis") or {}
    for path, value in (
        ("analysis->review->>revision", (old.get("review") or {}).get("revision")),
        ("analysis->>findings_updated_at", old.get("findings_updated_at")),
    ):
        query = query.is_(path, "null") if value is None else query.eq(path, str(value))
    if call.get("processed_at"):
        query = query.eq("processed_at", call["processed_at"])
    if not query.execute().data:
        raise HTTPException(409, "This recording changed. Reload it before saving.")


@router.post("/{call_id}/review")
def save_review(call_id: str, body: review.ReviewSave, user: dict = CurrentMember):
    call = _owned_call(call_id, user)
    analysis = dict(call.get("analysis") or {})
    old = analysis.get("review") or {}
    if call["status"] not in ("done", "failed") or old.get("revision", 0) != body.revision:
        raise HTTPException(409, "This recording changed. Reload it before saving.")
    base = _segments(call_id)
    if not base:
        raise HTTPException(422, "There is no transcript to review.")
    rows = {row["idx"]: row for row in base}
    edits = [edit.model_dump() for edit in body.segments]
    if len({edit["idx"] for edit in edits}) != len(edits):
        raise HTTPException(422, "Each transcript span can only be edited once.")
    for edit in edits:
        stamp = edit["start_sec"]
        if (edit["idx"] not in rows or not edit["text"].strip()
                or (stamp is not None and call.get("duration_sec") and stamp >= call["duration_sec"])):
            raise HTTPException(422, "A transcript span or playback time is invalid.")
    edits = [edit for edit in edits if any(rows[edit["idx"]].get(key) != value for key, value in edit.items())]
    record = {"revision": body.revision + 1, "segments": edits, "notes": body.notes,
              "source": call.get("processed_at"), "reviewer": user["username"],
              "updated_at": now_iso(), "approved_at": now_iso() if body.approve else None}
    previous_edits = old.get("segments", []) if old.get("source") == call.get("processed_at") else []
    record["findings_stale"] = bool(not body.approve and (edits != previous_edits or old.get("findings_stale")))
    analysis["review"] = record
    effective = review.reviewed_segments({**call, "analysis": analysis}, base)
    keys = (*review.FINDINGS, *(analysis.get("finding_labels") or {}))
    if set(body.findings) - set(keys):
        raise HTTPException(422, "A finding is no longer configured for this recording.")
    candidates = {key: item.model_dump() for key, item in body.findings.items()}
    record["findings"] = review.validate_findings(candidates, effective, keys)
    if any(item["quote"] and not record["findings"][key]["quote"] for key, item in candidates.items()):
        raise HTTPException(422, "Each evidence quote must be an exact part of its selected transcript span.")
    analysis_policy.mask_generated(record, analysis_policy.load({"id": user["company_id"]}))
    record["findings"] = {
        key: item for key, item in record["findings"].items()
        if item != (analysis.get("findings") or {}).get(key)
    }
    _save_review_analysis(call, analysis)
    return record


@router.post("/{call_id}/review/refresh")
def refresh_review(call_id: str, user: dict = CurrentMember):
    call = _owned_call(call_id, user)
    rows = review.reviewed_segments(call, _segments(call_id))
    if not rows or call["status"] not in ("done", "failed"):
        raise HTTPException(409, "Wait for transcription to finish.")
    workspace = company.get_company(user["company_id"])
    preset = model_gateway.active(workspace)
    if preset.task("analysis").enabled is False:
        raise HTTPException(409, "Analysis is disabled in the active preset.")
    try:
        result = analyzer.analyze_call(rows, workspace, preset, isolated=True)
    except analyzer.AnalysisError as exc:
        raise HTTPException(502, str(exc)) from exc
    analysis = dict(call.get("analysis") or {})
    manual = (analysis.get("review") or {}).get("findings") or {}
    labels = {key: value for key, value in (analysis.get("finding_labels") or {}).items() if key in manual}
    analysis.update(findings=result["findings"], finding_labels={**labels, **result["finding_labels"]},
                    classifications=result["classifications"], require_evidence=preset.require_evidence,
                    findings_updated_at=now_iso())
    if analysis.get("review"):
        analysis["review"] = {**analysis["review"], "approved_at": None, "findings_stale": False,
                              "revision": analysis["review"]["revision"] + 1}
    _save_review_analysis(call, analysis)
    return {"ok": True}


@router.get("/{call_id}")
def get_call(call_id: str, user: dict = CurrentMember):
    call = _owned_call(call_id, user)
    call["segments"] = review.reviewed_segments(call, _segments(call_id))
    call["playback_lead_in"] = model_gateway.active({"id": user["company_id"]}).lead_in
    return call


@router.get("/{call_id}/audio")
def audio_url(call_id: str, user: dict = CurrentMember):
    call = _owned_call(call_id, user)
    signed = get_db().storage.from_(get_settings().audio_bucket).create_signed_url(call["storage_path"], 3600)
    return {"url": signed.get("signedURL") or signed.get("signedUrl"), "mime_type": call["mime_type"]}


@router.post("/{call_id}/retry")
def retry_call(call_id: str, user: dict = CurrentMember):
    call = _owned_call(call_id, user)
    if call["status"] not in ("failed", "done"):
        raise HTTPException(409, "This call is still being processed.")
    queued = (get_db().table("calls").update({"status": "queued", "error": None})
              .eq("id", call_id).eq("status", call["status"]).execute().data)
    if not queued:
        raise HTTPException(409, "This call is already queued.")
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
    segs = review.reviewed_segments(call, _segments(call_id))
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
