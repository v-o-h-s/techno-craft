"""Evidence validation and reviewer overrides for a recording."""
from typing import Literal

from pydantic import BaseModel, Field

from app.services.analysis_policy import Key

FINDINGS = ("issue", "status", "commitment", "priority", "missing")


class Texts(BaseModel):
    en: str = Field("", max_length=2000)
    fr: str = Field("", max_length=2000)
    ar: str = Field("", max_length=2000)


class Finding(BaseModel):
    text: Texts = Field(default_factory=Texts)
    segment: int | None = Field(None, ge=0)
    quote: str = Field("", max_length=2000)


class SegmentEdit(BaseModel):
    idx: int = Field(ge=0)
    text: str = Field(min_length=1, max_length=30000)
    speaker: Literal["agent", "customer", "unknown"]
    start_sec: float | None = Field(None, ge=0, le=86400)


class ReviewSave(BaseModel):
    revision: int = Field(ge=0)
    segments: list[SegmentEdit] = Field(default_factory=list, max_length=1500)
    findings: dict[Key, Finding] = Field(default_factory=dict, max_length=29)
    notes: str = Field("", max_length=4000)
    approve: bool = False


def reviewed_segments(call: dict, rows: list[dict]) -> list[dict]:
    analysis = call.get("analysis") or {}
    edits = {edit["idx"]: edit for edit in (analysis.get("review") or {}).get("segments", [])}
    same_source = (analysis.get("review") or {}).get("source") == call.get("processed_at")
    result = []
    for row in rows:
        timing = (analysis.get("segment_timing") or {}).get(str(row["idx"]), "estimated")
        edit = edits.get(row["idx"]) if same_source else None
        if not edit:
            result.append({**row, "timing": timing})
            continue
        start_changed = edit["start_sec"] != row.get("start_sec")
        result.append({**row, **edit, "timing": "reviewed" if start_changed else timing,
                       "end_sec": None if start_changed else row.get("end_sec"),
                       "translation_en": row.get("translation_en") if edit["text"] == row["text"] else None})
    return result


def validate_findings(value: object, segments: list[dict], keys=FINDINGS) -> dict:
    if not isinstance(value, dict):
        return {}
    result = {}
    for key in keys:
        item = value.get(key)
        if not isinstance(item, dict):
            continue
        texts = item.get("text")
        if not isinstance(texts, dict):
            continue
        words = {lang: str(texts.get(lang) or "")[:2000] for lang in ("en", "fr", "ar")}
        idx = item.get("segment")
        quote = item.get("quote")
        if type(idx) is not int or not isinstance(quote, str) or not quote.strip() or not any(
            seg.get("idx", n) == idx and quote in seg["text"] for n, seg in enumerate(segments)
        ):
            idx, quote = None, ""
        result[key] = {"text": words, "segment": idx, "quote": quote[:2000]}
    return result


def review_reasons(call: dict) -> list[str]:
    analysis = call.get("analysis") or {}
    review = analysis.get("review") or {}
    if review.get("approved_at") and review.get("source") == call.get("processed_at"):
        return []
    if review.get("source") and review["source"] != call.get("processed_at"):
        return ["reprocessed"]
    findings = analysis.get("findings") or {}
    if call["status"] == "failed":
        return ["failed"]
    reasons = []
    if review.get("findings_stale"):
        reasons.append("stale")
    if review.get("revision"):
        reasons.append("draft")
    if analysis.get("require_evidence", True) and any(
        (findings.get(key) or {}).get("segment") is None for key in ("status", "commitment", "priority")
    ):
        reasons.append("verify")
    return reasons or ["awaiting"]

