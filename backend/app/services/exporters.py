import csv
import io
import json


def _ts(sec: float | None, sep: str = ",") -> str:
    sec = float(sec or 0)
    h, rem = divmod(int(sec), 3600)
    m, s = divmod(rem, 60)
    ms = int(round((sec - int(sec)) * 1000))
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


def call_txt(call: dict, segments: list[dict]) -> str:
    head = [
        f"Spectral transcript — {call['filename']}",
        f"Processed: {call.get('processed_at') or '-'}   Engine: {call.get('stt_engine') or '-'}",
        f"Language: {call.get('dominant_language') or '-'}   Purpose: {call.get('purpose') or '-'}",
        f"Sentiment: {call.get('sentiment') or '-'}   Satisfaction: {call.get('satisfaction_score') or '-'}/100",
        "",
        f"Summary: {call.get('summary') or '-'}",
        "",
        "=" * 60,
        "",
    ]
    body = [
        f"[{_ts(s['start_sec'], '.')[:-4]}] {s['speaker'].upper()}: {s['text']}"
        + (f"\n           EN: {s['translation_en']}" if s.get("translation_en") else "")
        for s in segments
    ]
    return "\n".join(head + body) + "\n"


def call_srt(segments: list[dict]) -> str:
    blocks = [
        f"{i + 1}\n{_ts(s['start_sec'])} --> {_ts(s['end_sec'])}\n{s['speaker'].capitalize()}: {s['text']}\n"
        for i, s in enumerate(segments)
    ]
    return "\n".join(blocks)


def call_json(call: dict, segments: list[dict]) -> str:
    return json.dumps({"call": call, "segments": segments}, ensure_ascii=False, indent=2, default=str)


def segments_csv(segments: list[dict]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["idx", "speaker", "start_sec", "end_sec", "language", "sentiment", "text", "translation_en"])
    for s in segments:
        w.writerow([s["idx"], s["speaker"], s["start_sec"], s["end_sec"], s.get("language"), s.get("sentiment"), s["text"], s.get("translation_en")])
    return "﻿" + buf.getvalue()


BATCH_COLUMNS = [
    "filename", "status", "duration_sec", "dominant_language", "purpose", "purpose_detail", "sentiment",
    "sentiment_score", "satisfaction", "satisfaction_score", "urgency", "resolution", "agent_score",
    "summary", "keywords", "error", "processed_at",
]


def batch_csv(calls: list[dict]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(BATCH_COLUMNS + ["transcript"])
    for c in calls:
        row = [("; ".join(c[k]) if isinstance(c.get(k), list) else c.get(k)) for k in BATCH_COLUMNS]
        w.writerow(row + [c.get("transcript")])
    return "﻿" + buf.getvalue()


def disposition(filename: str) -> dict:
    from urllib.parse import quote

    ascii_name = filename.encode("ascii", "ignore").decode() or "export"
    return {"Content-Disposition": f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename)}"}
