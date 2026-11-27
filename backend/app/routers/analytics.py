from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Query

from app.db import get_db
from app.security import CurrentMember

router = APIRouter(prefix="/api/analytics", tags=["analytics"])

# Call-center local time for time buckets.
LOCAL_TZ = ZoneInfo("Africa/Algiers")



def _avg(values) -> float | None:
    values = [float(v) for v in values if v is not None]
    return round(sum(values) / len(values), 2) if values else None


def _pct(part: int, whole: int) -> float | None:
    return round(100 * part / whole, 1) if whole else None


def _dist(calls: list[dict], key: str) -> list[dict]:
    counts = Counter(c.get(key) or "unknown" for c in calls)
    return [{"key": k, "count": v, "pct": _pct(v, len(calls))} for k, v in counts.most_common()]


def _keyword_counts(calls: list[dict]) -> list[dict]:
    counts = Counter()
    translations = {"fr": defaultdict(Counter), "ar": defaultdict(Counter)}
    for call in calls:
        words = call.get("keywords") or []
        counts.update(word.lower() for word in words)
        localized = (call.get("analysis") or {}).get("localized") or {}
        for language, by_word in translations.items():
            translated = (localized.get(language) or {}).get("keywords") or []
            if len(translated) == len(words):
                for word, label in zip(words, translated):
                    by_word[word.lower()][label] += 1
    return [
        {
            "word": word,
            "count": count,
            "labels": {
                language: by_word[word].most_common(1)[0][0]
                for language, by_word in translations.items() if word in by_word
            },
        }
        for word, count in counts.most_common(30)
    ]


@router.get("")
def analytics(
    user: dict = CurrentMember,
    days: int | None = Query(None, ge=1, le=365),
    start: datetime | None = None,
    end: datetime | None = None,
    granularity: str = Query("day", pattern="^(hour|day|week)$"),
    intent: list[str] = Query([]),
    sentiment: list[str] = Query([]),
    purpose: list[str] = Query([]),
):
    q = get_db().table("calls").select("*").eq("company_id", user["company_id"])
    if intent:
        q = q.in_("intent", intent)
    if sentiment:
        q = q.in_("sentiment", sentiment)
    if purpose:
        q = q.in_("purpose", purpose)
    if days:
        start = datetime.now(timezone.utc) - timedelta(days=days)
    if start:
        q = q.gte("created_at", start.isoformat())
    if end:
        q = q.lte("created_at", end.isoformat())
    all_calls = q.order("created_at").limit(5000).execute().data
    calls = [c for c in all_calls if c["status"] == "done"]
    n = len(calls)

    durations = [float(c["duration_sec"]) for c in calls if c.get("duration_sec")]
    kpis = {
        "total_calls": len(all_calls),
        "analyzed_calls": n,
        "failed_calls": sum(1 for c in all_calls if c["status"] == "failed"),
        "in_progress": sum(1 for c in all_calls if c["status"] in ("queued", "transcribing", "analyzing")),
        "total_duration_sec": round(sum(durations), 1),
        "avg_duration_sec": _avg(durations),
        "negative_rate": _pct(sum(1 for c in calls if c.get("sentiment") == "negative"), n),
        "avg_sentiment": _avg(c.get("sentiment_score") for c in calls),
        "complaint_rate": _pct(sum(1 for c in calls if c.get("intent") == "complaint"), n),
        "avg_agent_score": _avg(c.get("agent_score") for c in calls),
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
                "negative_rate": _pct(sum(1 for c in cs if c.get("sentiment") == "negative"), len(cs)),
                "avg_duration_sec": _avg(c.get("duration_sec") for c in cs),
                "avg_agent_score": _avg(c.get("agent_score") for c in cs),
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
            "avg_agent_score": _avg(c.get("agent_score") for c in cs),
        }
        for b, cs in sorted(series.items())
    ]


    risk_flags = Counter(f for c in calls for f in ((c.get("analysis") or {}).get("risk_flags") or []))
    trajectory = Counter((c.get("analysis") or {}).get("sentiment_trajectory") or "unknown" for c in calls)

    return {
        "kpis": kpis,
        "sentiment": _dist(calls, "sentiment"),
        "intent": _dist(calls, "intent"),
        "trajectory": [{"key": k, "count": v} for k, v in trajectory.most_common()],
        "purposes": purposes,
        "timeseries": timeseries,
        "keywords": _keyword_counts(calls),
        "risk_flags": [{"key": k, "count": v} for k, v in risk_flags.most_common()],
    }
