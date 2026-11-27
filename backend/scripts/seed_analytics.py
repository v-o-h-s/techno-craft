"""Seeds analyzed demo calls so the analytics page has something to show.

    uv run python -m scripts.seed_analytics                 # ~240 calls for apitest
    uv run python -m scripts.seed_analytics --count 400 --days 120
    uv run python -m scripts.seed_analytics --clear         # remove seeded calls only

Seeded rows are marked source="seed" and have no audio in storage.
"""

import argparse
import random
import uuid
from datetime import datetime, timedelta, timezone

from app.db import get_db
from app.services.mock_transcripts import SCRIPTS

SOURCE = "seed"

# purpose: (weight, {intent: weight}, P(negative), P(positive), duration range s, keywords, risk flags, mock script)
PROFILES: dict[str, tuple] = {
    "billing_dispute": (22, {"complaint": 7, "information_request": 2, "follow_up": 1}, 0.65, 0.1, (150, 420),
                        ["invoice", "estimated reading", "high bill", "refund", "reference number", "quarterly bill", "overcharge"],
                        ["financial_loss", "repeat_complaint", "churn_risk"], 0),
    "power_outage": (18, {"incident_report": 6, "complaint": 3, "emergency": 1}, 0.7, 0.05, (90, 300),
                     ["outage", "transformer", "restoration time", "neighbourhood", "no electricity", "repair crew"],
                     ["vulnerable_customer", "public_escalation", "financial_loss"], 1),
    "gas_emergency": (6, {"emergency": 9, "incident_report": 1}, 0.55, 0.05, (45, 180),
                      ["gas smell", "gas leak", "evacuation", "emergency crew", "staircase", "safety"],
                      ["safety_hazard", "vulnerable_customer"], 4),
    "meter_issue": (11, {"service_request": 5, "complaint": 3, "follow_up": 2}, 0.45, 0.15, (120, 360),
                    ["meter", "meter reading", "faulty meter", "technician visit", "index", "replacement"],
                    ["repeat_complaint", "financial_loss"], 3),
    "new_connection": (9, {"service_request": 7, "information_request": 3}, 0.1, 0.45, (180, 480),
                       ["new connection", "certificate of conformity", "building permit", "documents", "installation"],
                       [], 2),
    "payment_issue": (10, {"service_request": 4, "complaint": 3, "information_request": 3}, 0.35, 0.35, (90, 300),
                      ["online payment", "edahabia", "payment failed", "receipt", "baridimob", "double charge"],
                      ["financial_loss"], 5),
    "tariff_information": (8, {"information_request": 9, "other": 1}, 0.05, 0.6, (60, 240),
                           ["tariff", "price per kwh", "subsidy", "consumption tier", "winter rates"],
                           [], 6),
    "damage_compensation": (6, {"complaint": 7, "follow_up": 3}, 0.8, 0.05, (200, 540),
                            ["power surge", "damaged appliances", "compensation", "claim file", "legal action"],
                            ["legal_threat", "financial_loss", "repeat_complaint", "public_escalation"], 7),
    "technical_fault": (5, {"incident_report": 6, "service_request": 4}, 0.4, 0.2, (120, 360),
                        ["voltage drop", "flickering", "cable", "technician", "fault"],
                        ["safety_hazard"], 1),
    "staff_complaint": (3, {"complaint": 10}, 0.9, 0.0, (150, 400),
                        ["rude agent", "agency", "waiting time", "no callback", "manager"],
                        ["churn_risk", "public_escalation"], 0),
    "contract_change": (2, {"service_request": 8, "information_request": 2}, 0.1, 0.5, (150, 360),
                        ["contract", "name change", "new tenant", "termination", "transfer"],
                        [], 2),
}


def pick(weights: dict) -> str:
    return random.choices(list(weights), weights=list(weights.values()))[0]


def make_call(company_id: str, user_id: str, created: datetime, n: int) -> tuple[dict, list[dict]]:
    purpose = pick({p: v[0] for p, v in PROFILES.items()})
    _, intents, p_neg, p_pos, (dmin, dmax), kw_pool, risks, script_idx = PROFILES[purpose]
    intent = pick(intents)
    r = random.random()
    sentiment = "negative" if r < p_neg else "positive" if r < p_neg + p_pos else "neutral"
    score = {"negative": random.uniform(-0.9, -0.25), "neutral": random.uniform(-0.2, 0.2), "positive": random.uniform(0.25, 0.9)}[sentiment]
    trajectory = random.choices(["improved", "stable", "worsened"], weights=[2, 5, 3] if sentiment == "negative" else [5, 4, 1])[0]
    agent_score = max(20, min(98, int(random.gauss(78 if sentiment != "negative" else 64, 12))))
    keywords = random.sample(kw_pool, k=min(len(kw_pool), random.randint(4, 6)))
    risk_flags = [f for f in risks if random.random() < (0.35 if sentiment == "negative" else 0.08)]
    darija = round(random.uniform(0.3, 0.75), 2)
    french = round(random.uniform(0.15, 1 - darija), 2)
    language_mix = {"darija": darija, "french": french, "arabic": round(1 - darija - french, 2), "other": 0.0}
    emotions = {
        "anger": round(random.uniform(0.3, 0.9) if sentiment == "negative" else random.uniform(0, 0.2), 2),
        "frustration": round(random.uniform(0.4, 0.9) if sentiment == "negative" else random.uniform(0, 0.3), 2),
        "anxiety": round(random.uniform(0.5, 0.9) if intent == "emergency" else random.uniform(0, 0.4), 2),
        "satisfaction": round(random.uniform(0.5, 0.9) if sentiment == "positive" else random.uniform(0, 0.3), 2),
        "calm": round(random.uniform(0.4, 0.9) if sentiment != "negative" else random.uniform(0, 0.3), 2),
    }
    label = purpose.replace("_", " ")
    summary = f"Customer called about a {label}. The agent logged the request and explained the next steps."
    analysis = {
        "dominant_language": "mixed",
        "language_mix": language_mix,
        "code_switching": random.choice(["medium", "high"]),
        "sentiment": sentiment,
        "sentiment_score": round(score, 2),
        "sentiment_trajectory": trajectory,
        "purpose": purpose,
        "purpose_detail": f"The customer is calling about a {label}.",
        "summary": summary,
        "keywords": keywords,
        "topics": [label],
        "intent": intent,
        "emotions": emotions,
        "risk_flags": risk_flags,
        "action_items": [f"Follow up on the {label} within 48 hours."],
        "agent_score": agent_score,
        "agent_feedback": "Confirm the customer's reference number earlier in the call.",
        "customer_entities": {"location": None, "reference_number": None, "amount_da": None, "deadline": None},
    }

    call_id = str(uuid.uuid4())
    duration = round(random.uniform(dmin, dmax), 1)
    script = SCRIPTS[script_idx]
    step = duration / len(script)
    segments = [
        {
            "call_id": call_id,
            "idx": i,
            "speaker": speaker,
            "start_sec": round(i * step, 2),
            "end_sec": round((i + 1) * step, 2),
            "text": text,
            "language": "mixed",
            "sentiment": sentiment if speaker == "customer" else "neutral",
            "translation_en": None,
        }
        for i, (speaker, text) in enumerate(script)
    ]
    row = {
        "id": call_id,
        "user_id": user_id,
        "company_id": company_id,
        "filename": f"seed-{purpose.replace('_', '-')}-{n:04d}.mp3",
        "storage_path": f"{company_id}/seed/{call_id}.mp3",
        "mime_type": "audio/mpeg",
        "size_bytes": int(duration * 16000),
        "duration_sec": duration,
        "status": "done",
        "transcript": "\n".join(f"{s.capitalize()}: {t}" for s, t in script),
        "stt_engine": "seed",
        "stt_confidence": round(random.uniform(0.82, 0.97), 2),
        "dominant_language": "mixed",
        "language_mix": language_mix,
        "sentiment": sentiment,
        "sentiment_score": round(score, 2),
        "purpose": purpose,
        "purpose_detail": analysis["purpose_detail"],
        "summary": summary,
        "keywords": keywords,
        "intent": intent,
        "emotions": emotions,
        "action_items": analysis["action_items"],
        "agent_score": agent_score,
        "analysis": analysis,
        "analysis_model": "seed",
        "processing_ms": random.randint(6000, 30000),
        "created_at": created.isoformat(),
        "processed_at": (created + timedelta(seconds=40)).isoformat(),
        "external_id": f"SEED-{created:%Y%m%d}-{n:04d}",
        "source": SOURCE,
    }
    return row, segments


def call_time(days: int) -> datetime:
    """Random moment in the last `days` days, weighted toward working hours (Algiers, UTC+1)."""
    day = datetime.now(timezone.utc) - timedelta(days=random.uniform(0, days))
    hour = int(min(22, max(7, random.gauss(12, 3)))) - 1
    return day.replace(hour=hour, minute=random.randint(0, 59), second=random.randint(0, 59), microsecond=0)


def clear(company_id: str) -> int:
    db = get_db()
    ids = [r["id"] for r in db.table("calls").select("id").eq("company_id", company_id).eq("source", SOURCE).execute().data]
    for i in range(0, len(ids), 100):
        chunk = ids[i : i + 100]
        db.table("segments").delete().in_("call_id", chunk).execute()
        db.table("calls").delete().in_("id", chunk).execute()
    return len(ids)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--username", default="apitest")
    ap.add_argument("--count", type=int, default=240)
    ap.add_argument("--days", type=int, default=90)
    ap.add_argument("--clear", action="store_true", help="only delete previously seeded calls")
    args = ap.parse_args()

    users = get_db().table("app_users").select("id,company_id").eq("username", args.username).limit(1).execute().data
    if not users or not users[0]["company_id"]:
        raise SystemExit(f"No user '{args.username}' with a company.")
    user = users[0]

    removed = clear(user["company_id"])
    print(f"Removed {removed} previously seeded calls.")
    if args.clear:
        return

    pairs = [make_call(user["company_id"], user["id"], call_time(args.days), n) for n in range(args.count)]
    db = get_db()
    for i in range(0, len(pairs), 50):
        chunk = pairs[i : i + 50]
        db.table("calls").insert([c for c, _ in chunk]).execute()
        db.table("segments").insert([s for _, segs in chunk for s in segs]).execute()
    print(f"Seeded {len(pairs)} calls over the last {args.days} days for '{args.username}'.")


if __name__ == "__main__":
    main()
