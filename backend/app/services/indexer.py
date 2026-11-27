"""Turns an analysed call into embedded chunks the assistant can search by meaning.

Each call gets one summary chunk (what the call was about) and overlapping windows
of transcript lines, each line followed by its English translation when there is one,
so a question in English, French or Darija lands on the right part of the call.
"""

from app.db import get_db
from app.services import embeddings

WINDOW = 6  # transcript lines per chunk
STEP = 5  # one line of overlap between windows
MAX_CHARS = 2400


def call_label(call: dict) -> str:
    return call.get("external_id") or call.get("filename") or call["id"][:8]


def _speaker(s: str | None) -> str:
    return {"agent": "Agent", "customer": "Customer"}.get(s or "", "Speaker")


def build_chunks(call: dict, segments: list[dict]) -> list[dict]:
    a = call.get("analysis") or {}
    head = [
        f"Call {call_label(call)} on {(call.get('created_at') or '')[:10]}.",
        f"Purpose: {(call.get('purpose') or 'other').replace('_', ' ')}. Intent: {(call.get('intent') or '-').replace('_', ' ')}. "
        f"Customer sentiment: {call.get('sentiment') or '-'}.",
    ]
    if call.get("purpose_detail"):
        head.append(call["purpose_detail"])
    if call.get("summary"):
        head.append(f"Summary: {call['summary']}")
    if call.get("keywords"):
        head.append("Keywords: " + ", ".join(call["keywords"]))
    if a.get("risk_flags"):
        head.append("Risk flags: " + ", ".join(f.replace("_", " ") for f in a["risk_flags"]))
    if call.get("action_items"):
        head.append("Follow-up: " + "; ".join(call["action_items"]))
    chunks = [{"kind": "summary", "seg_from": None, "seg_to": None, "start_sec": 0, "content": "\n".join(head)[:MAX_CHARS]}]

    for start in range(0, len(segments), STEP):
        window = segments[start : start + WINDOW]
        if not window or (start and len(window) <= WINDOW - STEP):
            break
        lines = []
        for s in window:
            lines.append(f"{_speaker(s.get('speaker'))}: {s['text']}")
            if s.get("translation_en"):
                lines.append(f"  (English: {s['translation_en']})")
        chunks.append({
            "kind": "transcript",
            "seg_from": window[0]["idx"],
            "seg_to": window[-1]["idx"],
            "start_sec": window[0].get("start_sec"),
            "content": "\n".join(lines)[:MAX_CHARS],
        })
    return chunks


def index_call(call_id: str) -> int:
    """(Re)builds a call's embeddings; returns how many chunks were stored."""
    db = get_db()
    rows = db.table("calls").select("*").eq("id", call_id).limit(1).execute().data
    if not rows or rows[0]["status"] != "done":
        return 0
    call = rows[0]
    segments = db.table("segments").select("idx, speaker, start_sec, text, translation_en").eq("call_id", call_id).order("idx").execute().data
    chunks = build_chunks(call, segments)
    vectors = embeddings.embed([c["content"] for c in chunks])
    db.table("call_embeddings").delete().eq("call_id", call_id).execute()
    db.table("call_embeddings").insert(
        [{**c, "call_id": call_id, "company_id": call["company_id"], "embedding": embeddings.to_pg(v)} for c, v in zip(chunks, vectors)]
    ).execute()
    return len(chunks)
