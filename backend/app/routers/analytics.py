from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Query

from app.db import get_db
from app.security import CurrentUser

router = APIRouter(prefix="/api/analytics", tags=["analytics"])

# Call-center local time for time buckets and the activity heatmap.
LOCAL_TZ = ZoneInfo("Africa/Algiers")

EMOTIONS = ("anger", "frustration", "anxiety", "satisfaction", "calm")


def _avg(values) -> float | None:
    values = [float(v) for v in values if v is not None]
    return round(sum(values) / len(values), 2) if values else None


def _pct(part: int, whole: int) -> float | None:
    return round(100 * part / whole, 1) if whole else None


def _dist(calls: list[dict], key: str) -> list[dict]:
    counts = Counter(c.get(key) or "unknown" for c in calls)
    return [{"key": k, "count": v, "pct": _pct(v, len(calls))} for k, v in counts.most_common()]


@router.get("")
def analytics(
    user: dict = CurrentUser,
    days: int | None = Query(None, ge=1, le=365),
    start: datetime | None = None,
    end: datetime | None = None,
    batch_id: str | None = None,
    granularity: str = Query("day", pattern="^(hour|day|week)$"),
):
    q = get_db().table("calls").select("*").eq("user_id", user["id"])
    if batch_id:
        q = q.eq("batch_id", batch_id)
    if days:
        start = datetime.now(timezone.utc) - timedelta(days=days)
    if start:
        q = q.gte("created_at", start.isoformat())
    if end:
        q = q.lte("created_at", end.isoformat())
    all_calls = q.order("created_at").limit(5000).execute().data
    calls = [c for c in all_calls if c["status"] == "done"]
    n = len(calls)

    batches_q = get_db().table("batches").select("id, name, created_at, status").eq("user_id", user["id"])
    if batch_id:
        batches_q = batches_q.eq("id", batch_id)
    batches = batches_q.order("created_at", desc=True).limit(50).execute().data

    durations = [float(c["duration_sec"]) for c in calls if c.get("duration_sec")]
    kpis = {
        "total_calls": len(all_calls),
        "analyzed_calls": n,
        "failed_calls": sum(1 for c in all_calls if c["status"] == "failed"),
        "in_progress": sum(1 for c in all_calls if c["status"] in ("queued", "transcribing", "analyzing")),
        "total_batches": len({c["batch_id"] for c in all_calls}),
        "total_duration_sec": round(sum(durations), 1),
        "avg_duration_sec": _avg(durations),
        "avg_satisfaction": _avg(c.get("satisfaction_score") for c in calls),
        "satisfaction_rate": _pct(sum(1 for c in calls if c.get("satisfaction") == "satisfied"), n),
        "negative_rate": _pct(sum(1 for c in calls if c.get("sentiment") == "negative"), n),
        "avg_sentiment": _avg(c.get("sentiment_score") for c in calls),
        "resolution_rate": _pct(sum(1 for c in calls if c.get("resolution") == "resolved"), n),
        "escalation_rate": _pct(sum(1 for c in calls if c.get("resolution") == "escalated"), n),
        "critical_calls": sum(1 for c in calls if c.get("urgency") == "critical"),
        "avg_agent_score": _avg(c.get("agent_score") for c in calls),
        "avg_processing_ms": _avg(c.get("processing_ms") for c in calls),
        "avg_stt_confidence": _avg(c.get("stt_confidence") for c in calls),
        "code_switching_rate": _pct(sum(1 for c in calls if c.get("dominant_language") == "mixed"), n),
    }

    # Purpose breakdown with quality per purpose.
    by_purpose: dict[str, list[dict]] = defaultdict(list)
    for c in calls:
        by_purpose[c.get("purpose") or "other"].append(c)
    purposes = sorted(
        (
            {
                "key": p,
                "count": len(cs),
                "pct": _pct(len(cs), n),
                "avg_satisfaction": _avg(c.get("satisfaction_score") for c in cs),
                "negative_rate": _pct(sum(1 for c in cs if c.get("sentiment") == "negative"), len(cs)),
                "resolution_rate": _pct(sum(1 for c in cs if c.get("resolution") == "resolved"), len(cs)),
                "avg_duration_sec": _avg(c.get("duration_sec") for c in cs),
            }
            for p, cs in by_purpose.items()
        ),
        key=lambda x: -x["count"],
    )

    # Time series.
    def bucket(ts: str) -> str:
        d = datetime.fromisoformat(ts).astimezone(LOCAL_TZ)
        if granularity == "hour":
            return d.strftime("%Y-%m-%dT%H:00")
        if granularity == "week":
            return (d - timedelta(days=d.weekday())).strftime("%Y-%m-%d")
        return d.strftime("%Y-%m-%d")

    series: dict[str, list[dict]] = defaultdict(list)
    for c in calls:
        series[bucket(c["created_at"])].append(c)
    timeseries = [
        {
            "bucket": b,
            "calls": len(cs),
            "positive": sum(1 for c in cs if c.get("sentiment") == "positive"),
            "neutral": sum(1 for c in cs if c.get("sentiment") == "neutral"),
            "negative": sum(1 for c in cs if c.get("sentiment") == "negative"),
            "avg_satisfaction": _avg(c.get("satisfaction_score") for c in cs),
            "avg_agent_score": _avg(c.get("agent_score") for c in cs),
        }
        for b, cs in sorted(series.items())
    ]

    # Weekday x hour activity heatmap.
    heat = Counter()
    for c in calls:
        d = datetime.fromisoformat(c["created_at"]).astimezone(LOCAL_TZ)
        heat[(d.weekday(), d.hour)] += 1
    heatmap = [{"weekday": wd, "hour": h, "count": v} for (wd, h), v in heat.items()]

    keywords = Counter(k.lower() for c in calls for k in (c.get("keywords") or []))
    risk_flags = Counter(f for c in calls for f in ((c.get("analysis") or {}).get("risk_flags") or []))
    trajectory = Counter((c.get("analysis") or {}).get("sentiment_trajectory") or "unknown" for c in calls)
    code_switch = Counter((c.get("analysis") or {}).get("code_switching") or "unknown" for c in calls)
    emotions = {e: _avg((c.get("emotions") or {}).get(e) for c in calls) for e in EMOTIONS}
    lang_share = {
        k: _avg((c.get("language_mix") or {}).get(k) for c in calls) for k in ("darija", "french", "arabic", "other")
    }

    # Per-batch comparison.
    by_batch: dict[str, list[dict]] = defaultdict(list)
    for c in all_calls:
        by_batch[c["batch_id"]].append(c)
    batch_rows = []
    for b in batches:
        cs = by_batch.get(b["id"], [])
        done = [c for c in cs if c["status"] == "done"]
        if not cs:
            continue
        top = Counter(c.get("purpose") for c in done).most_common(1)
        batch_rows.append(
            {
                **b,
                "calls": len(cs),
                "analyzed": len(done),
                "avg_satisfaction": _avg(c.get("satisfaction_score") for c in done),
                "negative_rate": _pct(sum(1 for c in done if c.get("sentiment") == "negative"), len(done)),
                "resolution_rate": _pct(sum(1 for c in done if c.get("resolution") == "resolved"), len(done)),
                "avg_agent_score": _avg(c.get("agent_score") for c in done),
                "critical": sum(1 for c in done if c.get("urgency") == "critical"),
                "top_purpose": top[0][0] if top else None,
                "total_duration_sec": round(sum(float(c.get("duration_sec") or 0) for c in cs), 1),
            }
        )

    slim = lambda c: {k: c.get(k) for k in ("id", "filename", "purpose", "sentiment", "satisfaction_score", "urgency", "resolution", "summary", "created_at", "batch_id")}
    attention = sorted(
        (c for c in calls if c.get("urgency") in ("high", "critical") or c.get("resolution") in ("escalated", "unresolved") or c.get("sentiment") == "negative"),
        key=lambda c: ({"critical": 0, "high": 1}.get(c.get("urgency"), 2), c.get("satisfaction_score") or 0),
    )[:8]

    return {
        "kpis": kpis,
        "sentiment": _dist(calls, "sentiment"),
        "satisfaction": _dist(calls, "satisfaction"),
        "urgency": _dist(calls, "urgency"),
        "resolution": _dist(calls, "resolution"),
        "language": _dist(calls, "dominant_language"),
        "language_share": lang_share,
        "code_switching": [{"key": k, "count": v} for k, v in code_switch.most_common()],
        "trajectory": [{"key": k, "count": v} for k, v in trajectory.most_common()],
        "purposes": purposes,
        "timeseries": timeseries,
        "heatmap": heatmap,
        "keywords": [{"word": w, "count": v} for w, v in keywords.most_common(30)],
        "risk_flags": [{"key": k, "count": v} for k, v in risk_flags.most_common()],
        "emotions": emotions,
        "satisfaction_histogram": [
            {"range": f"{lo}-{lo + 9}", "count": sum(1 for c in calls if c.get("satisfaction_score") is not None and lo <= c["satisfaction_score"] <= lo + 9 + (1 if lo == 90 else 0))}
            for lo in range(0, 100, 10)
        ],
        "batches": batch_rows,
        "attention": [slim(c) for c in attention],
    }
