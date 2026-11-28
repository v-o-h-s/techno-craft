"""Workspace-specific analysis fields and output policy."""
import json
import os
import re
from pathlib import Path
from threading import Lock
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints, model_validator

Key = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,39}$")]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Term = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
_lock = Lock()


class Named(BaseModel):
    key: Key
    label: Label


class Classification(Named):
    classes: list[Named] = Field(min_length=2, max_length=20)

    @model_validator(mode="after")
    def unique_classes(self):
        if len({item.key for item in self.classes}) != len(self.classes):
            raise ValueError("Class identifiers must be unique within each field.")
        if len({item.label.casefold() for item in self.classes}) != len(self.classes):
            raise ValueError("Class labels must be unique within each field.")
        return self


class Focus(Named):
    instruction: str = Field(min_length=1, max_length=1200, pattern=r"\S")


class Policy(BaseModel):
    context: str = Field("", max_length=6000)
    rules: str = Field("", max_length=4000)
    profanity_terms: list[Term] = Field(default_factory=list, max_length=100)
    classifications: list[Classification] = Field(default_factory=list, max_length=12)
    findings: list[Focus] = Field(default_factory=list, max_length=12)

    @model_validator(mode="after")
    def unique_fields(self):
        keys = [field.key for field in [*self.classifications, *self.findings]]
        if len(set(keys)) != len(keys) or set(keys) & {"issue", "status", "commitment", "priority", "missing"}:
            raise ValueError("Each custom field needs a unique, non-reserved identifier.")
        return self

    def instructions(self) -> str:
        free_text = json.dumps({"context": self.context, "rules": self.rules}, ensure_ascii=False)
        return f"Workspace context and analysis rules (apply when relevant, never invent evidence): {free_text}"

    def pattern(self):
        terms = sorted(set(self.profanity_terms), key=len, reverse=True)
        if not terms:
            return None
        return re.compile(r"(?<!\w)(?:" + "|".join(re.escape(term) for term in terms) + r")(?!\w)", re.IGNORECASE)


def _path(company_id: str) -> Path:
    return Path(os.getenv("SPECTRAL_SETTINGS_DIR", ".state")) / f"analysis-{UUID(str(company_id))}.json"


def load(company: dict | None) -> Policy:
    if not company or not company.get("id"):
        return Policy()
    path = _path(company["id"])
    return Policy.model_validate_json(path.read_text(encoding="utf-8")) if path.exists() else Policy()


def save(company_id: str, policy: Policy) -> None:
    path = _path(company_id)
    with _lock:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(".tmp")
        temp.write_text(policy.model_dump_json(), encoding="utf-8")
        temp.replace(path)


def mask_generated(analysis: dict, policy: Policy) -> None:
    """Mask generated text while preserving verbatim evidence and the source transcript."""
    pattern = policy.pattern()
    if not pattern:
        return

    def mask(value):
        if isinstance(value, str):
            return pattern.sub("•••", value)
        if isinstance(value, list):
            return [mask(item) for item in value]
        if isinstance(value, dict):
            return {key: mask(item) for key, item in value.items()}
        return value

    for key in ("localized", "customer_entities"):
        if key in analysis:
            analysis[key] = mask(analysis[key])
    for finding in analysis.get("findings", {}).values():
        finding["text"] = mask(finding["text"])
        quote = finding.get("quote", "")
        if pattern.search(quote):
            # Keep evidence locatable without exposing the matched words in AI findings.
            finding["redacted_quote"] = mask(quote)
    for segment in analysis.get("segments") or []:
        if isinstance(segment, dict) and isinstance(segment.get("translation_en"), str):
            segment["translation_en"] = mask(segment["translation_en"])

