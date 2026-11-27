"""Keyword search inside transcripts, shared by the calls list and the assistant."""

from app.db import get_db


def safe_term(q: str) -> str:
    """Strips characters that would break a PostgREST or() filter."""
    return q.replace(",", " ").replace("(", " ").replace(")", " ").strip()


def transcript_hits(company_id: str, q: str) -> dict[str, list[dict]]:
    """Transcript lines matching q (original text or English translation), grouped by call."""
    safe = safe_term(q)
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
