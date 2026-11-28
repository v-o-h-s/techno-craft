"""The shapes the public /v1 API and webhooks return. Kept separate from the DB rows
so internal columns (storage paths, models, cost metrics) never leak to integrators."""

from app.services import company as companies

CALL_COLUMNS = (
    "id, company_id, external_id, source, filename, status, error, duration_sec, created_at, processed_at, "
    "dominant_language, sentiment, sentiment_score, purpose, purpose_detail, intent, summary, keywords, "
    "action_items, agent_score, analysis"
)


def call_resource(call: dict, company: dict | None) -> dict:
    a = call.get("analysis") or {}
    labels = {c["key"]: companies.category_label(c) for c in companies.categories(company)}
    analysis = None
    if call["status"] == "done":
        analysis = {
            "summary": call.get("summary"),
            "language": call.get("dominant_language"),
            "sentiment": {
                "label": call.get("sentiment"),
                "score": _num(call.get("sentiment_score")),
                "trajectory": a.get("sentiment_trajectory"),
            },
            "purpose": {
                "key": call.get("purpose"),
                "label": labels.get(call.get("purpose")),
                "detail": call.get("purpose_detail"),
            },
            "intent": call.get("intent"),
            "risk_flags": a.get("risk_flags") or [],
            "action_items": call.get("action_items") or [],
            "entities": a.get("customer_entities") or {},
            "keywords": call.get("keywords") or [],
            "topics": a.get("topics") or [],
            "agent": {"score": call.get("agent_score"), "feedback": a.get("agent_feedback")},
        }
    return {
        "id": call["id"],
        "object": "call",
        "external_id": call.get("external_id"),
        "source": call.get("source"),
        "filename": call.get("filename"),
        "status": call["status"],
        "error": call.get("error"),
        "duration_sec": _num(call.get("duration_sec")),
        "created_at": call["created_at"],
        "processed_at": call.get("processed_at"),
        "analysis": analysis,
    }


def transcript_resource(call: dict, segments: list[dict]) -> dict:
    translation = " ".join(s["translation_en"] for s in segments if s.get("translation_en"))
    return {
        "object": "transcript",
        "call_id": call["id"],
        "external_id": call.get("external_id"),
        "language": call.get("dominant_language"),
        "text": "\n".join(f"{s['speaker']}: {s['text']}" for s in segments),
        "translation": translation or None,
        "translation_language": "en" if translation else None,
        "segments": [
            {
                "index": s["idx"],
                "speaker": s["speaker"],
                "start_sec": _num(s.get("start_sec")),
                "end_sec": _num(s.get("end_sec")),
                "text": s["text"],
                "translation_en": s.get("translation_en"),
            }
            for s in segments
        ],
    }


def _num(v):
    return float(v) if v is not None else None
