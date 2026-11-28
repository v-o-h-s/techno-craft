"""Workspace presets and the local/hosted chat transports."""
from dataclasses import dataclass
from pathlib import Path
from threading import Lock
from typing import Literal
import json
import os

import httpx
from pydantic import BaseModel, Field

from app.config import get_settings

TASKS = ("analysis", "cleanup", "translation", "assistant")
lock = Lock()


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
    asr_engine: Literal["configured", "http", "mock", "openrouter"] = "configured"
    checkpoint: str = Field("", max_length=80)
    language: str = Field("ar", pattern=r"^[a-z]{2,3}$")
    punctuation: bool = True
    channel_roles: Literal["none", "agent_left", "caller_left"] = "none"
    chunk_seconds: int = Field(0, ge=0, le=30)
    lead_in: float = Field(0.4, ge=0, le=5)
    priority_instructions: str = Field("", max_length=3000)
    category_instructions: str = Field("", max_length=3000)
    require_evidence: bool = True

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
    pass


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
            message = response.json()["choices"][0]["message"]
            if not isinstance(message, dict) or not (message.get("content") or message.get("tool_calls")):
                raise ValueError("Empty message")
            return message
        except httpx.HTTPStatusError as exc:
            raise ModelError(f"Model endpoint returned HTTP {exc.response.status_code}.") from exc
        except (httpx.RequestError, ValueError, KeyError, IndexError, TypeError) as exc:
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
    if json_output and "generativelanguage.googleapis.com/" in transport.base:
        payload["response_format"] = {"type": "json_object"}
        payload["reasoning_effort"] = "minimal" if model == "gemini-3.1-flash-lite" else "low"
    return transport.call(payload, task.timeout or get_settings().llm_timeout_s)

