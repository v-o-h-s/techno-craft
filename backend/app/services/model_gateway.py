"""Workspace presets and the local/hosted chat transports."""
from dataclasses import dataclass
from pathlib import Path
from threading import Lock
from typing import Literal
from urllib.parse import urlsplit
import json
import logging
import os

import httpx
from pydantic import BaseModel, Field, field_validator

from app.config import get_settings

TASKS = ("analysis", "cleanup", "translation", "assistant")
lock = Lock()
log = logging.getLogger(__name__)


class Task(BaseModel):
    provider: Literal["inherit", "local", "hosted"] = "inherit"
    endpoint: str = Field("", max_length=80)
    model: str = Field("", max_length=160)
    instructions: str = Field("", max_length=6000)
    temperature: float | None = Field(None, ge=0, le=2)
    output_limit: int | None = Field(None, ge=128, le=32768)
    timeout: float | None = Field(None, ge=5, le=600)
    enabled: bool | None = None
    tools: bool | None = None


class Preset(BaseModel):
    name: str = Field("Default", max_length=80)
    default: Task = Field(default_factory=Task)
    tasks: dict[Literal["analysis", "cleanup", "translation", "assistant"], Task] = Field(default_factory=dict)
    asr_engine: Literal["configured", "http", "mock"] = "configured"
    checkpoint: str = Field("", max_length=80)
    language: str = Field("ar", pattern=r"^[a-z]{2,3}$")
    punctuation: bool = True
    asr_translate: bool = True
    channel_roles: Literal["none", "agent_left", "caller_left"] = "none"
    chunk_seconds: int = Field(0, ge=0, le=30)
    lead_in: float = Field(0.4, ge=0, le=5)
    priority_instructions: str = Field("", max_length=3000)
    category_instructions: str = Field("", max_length=3000)
    require_evidence: bool = True

    @field_validator("asr_engine", mode="before")
    @classmethod
    def _known_engine(cls, value):
        # Presets saved before an engine was removed fall back to the server default.
        return value if value in ("configured", "http", "mock") else "configured"

    def task(self, name: str) -> Task:
        values = self.default.model_dump(exclude_defaults=True)
        override = self.tasks.get(name, Task()).model_dump(exclude_defaults=True)
        if override.get("provider", values.get("provider")) != values.get("provider") or (
            "endpoint" in override and override["endpoint"] != values.get("endpoint")
        ):
            values.pop("endpoint", None)
            values.pop("model", None)
        values.update(override)
        return Task.model_validate(values)


def _path(company_id: str) -> Path:
    from uuid import UUID
    return Path(os.getenv("SPECTRAL_SETTINGS_DIR", ".state")) / f"{UUID(str(company_id))}.json"


def state(company_id: str) -> dict:
    path = _path(company_id)
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {"active": Preset().model_dump(), "previous": None, "saved": {}}


def active(company: dict | None) -> Preset:
    return Preset.model_validate(state(company["id"])["active"]) if company and company.get("id") else Preset()


def change(company_id: str, action: str, preset: Preset | None) -> dict:
    with lock:
        current = state(company_id)
        if action == "rollback":
            if current["previous"] is None:
                raise ValueError("No previous preset to restore.")
            current["active"], current["previous"] = current["previous"], current["active"]
        elif preset:
            data = preset.model_dump()
            current["saved"][preset.name] = data
            if action == "activate":
                current["previous"], current["active"] = current["active"], data
        else:
            raise ValueError("A preset is required.")
        path = _path(company_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(current, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)
        return current


class ModelError(Exception):
    def __init__(self, message: str, *, retryable: bool = False):
        super().__init__(message)
        self.retryable = retryable


@dataclass(frozen=True)
class ChatTransport:
    base: str
    key: str

    def call(self, payload: dict, timeout: float) -> dict:
        if not self.base:
            raise ModelError("This endpoint profile is not configured.")
        headers = {"Authorization": f"Bearer {self.key}"} if self.key else {}
        try:
            response = httpx.post(f"{self.base.rstrip('/')}/chat/completions", headers=headers, json=payload, timeout=timeout)
            response.raise_for_status()
            body = response.json()
            message = body["choices"][0]["message"]
            if not isinstance(message, dict) or not (message.get("content") or message.get("tool_calls")):
                raise ValueError("Empty message")
            provider = "openrouter" if urlsplit(self.base).hostname == "openrouter.ai" else None
            return {**message, "_spectral_model": body.get("model") or payload["model"], "_spectral_provider": provider}
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            raise ModelError(f"Model endpoint returned HTTP {status}.",
                             retryable=status in (402, 408, 429) or status >= 500) from exc
        except httpx.RequestError as exc:
            raise ModelError(f"Model endpoint failed ({type(exc).__name__}).", retryable=True) from exc
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise ModelError(f"Model endpoint failed ({type(exc).__name__}).") from exc


class LocalModel(ChatTransport):
    def __init__(self):
        super().__init__(os.getenv("SPECTRAL_LOCAL_LLM_URL", ""), os.getenv("SPECTRAL_LOCAL_LLM_KEY", ""))


def hosted_profiles() -> dict:
    return json.loads(os.getenv("SPECTRAL_HOSTED_LLM_PROFILES", "{}"))


class HostedModel(ChatTransport):
    def __init__(self, endpoint=""):
        if endpoint:
            profile = hosted_profiles().get(endpoint) or {}
            super().__init__(profile.get("url", ""), os.getenv(profile.get("key_env", ""), ""))
            return
        settings = get_settings()
        super().__init__(settings.llm_base_url, settings.llm_api_key)


def model_name(name: str, task: Task) -> str:
    settings = get_settings()
    if task.model:
        return task.model
    if task.provider == "local":
        return os.getenv("SPECTRAL_LOCAL_LLM_MODEL", "")
    if task.endpoint:
        return (hosted_profiles().get(task.endpoint) or {}).get("model", "")
    return (settings.assistant_model if name == "assistant" else "") or settings.llm_model


def complete(name: str, task: Task, messages: list[dict], *, tools=None, json_output=False) -> dict:
    transport = LocalModel() if task.provider == "local" else HostedModel(task.endpoint)
    model = model_name(name, task)
    if not model:
        raise ModelError("Choose a model for this endpoint.")
    payload = {"model": model, "messages": messages,
               "temperature": task.temperature if task.temperature is not None else (0.3 if name == "assistant" else 0.2),
               "stream": False}
    if tools and task.tools is not False:
        payload["tools"] = tools
    if task.output_limit:
        payload["max_tokens"] = task.output_limit
    settings = get_settings()
    host = urlsplit(transport.base).hostname
    if json_output and host in ("generativelanguage.googleapis.com", "openrouter.ai"):
        payload["response_format"] = {"type": "json_object"}

    timeout = task.timeout or settings.llm_timeout_s
    try:
        return transport.call(payload, timeout)
    except ModelError as primary:
        if (not primary.retryable or task.provider == "local" or task.endpoint
                or not settings.fallback_llm_base_url or not settings.fallback_llm_model):
            raise
        log.warning("Primary model endpoint unavailable for %s (%s); retrying the fallback endpoint.", name, primary)
        fallback = ChatTransport(settings.fallback_llm_base_url, settings.fallback_llm_api_key)
        try:
            return fallback.call({**payload, "model": settings.fallback_llm_model}, timeout)
        except ModelError as secondary:
            raise ModelError(f"Primary: {primary} Fallback: {secondary}") from secondary
