from concurrent.futures import ThreadPoolExecutor
import json
import os
from time import monotonic
from typing import Literal

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.config import get_settings
from app.routers.calls import _owned_call, _segments
from app.security import CurrentOwner
from app.services import analyzer, assistant, company, model_gateway, review

router = APIRouter(prefix="/api/dev", tags=["presentation settings"])


class Change(BaseModel):
    action: Literal["save", "activate", "rollback"]
    preset: model_gateway.Preset | None = None


class Trial(BaseModel):
    call_id: str
    preset: model_gateway.Preset
    task: Literal["analysis", "cleanup", "translation", "assistant"] = "analysis"


@router.get("")
def read(user: dict = CurrentOwner):
    state = model_gateway.state(user["company_id"])
    active = model_gateway.Preset.model_validate(state["active"])
    settings = get_settings()
    health = None
    if settings.stt_provider == "http":
        try:
            response = httpx.get(settings.stt_url.rsplit("/", 1)[0] + "/health", timeout=2)
            response.raise_for_status()
            health = response.json()
        except (httpx.HTTPError, ValueError):
            health = {"ready": False}
    return {
        **state,
        "active": active.model_dump(),
        "effective": {name: {**active.task(name).model_dump(),
                             "model": model_gateway.model_name(name, active.task(name))}
                      for name in model_gateway.TASKS},
        "checkpoints": sorted(json.loads(os.getenv("SPECTRAL_ASR_PROFILES", "{}"))),
        "hosted_profiles": sorted(model_gateway.hosted_profiles()),
        "local_configured": bool(model_gateway.LocalModel().base),
        "asr": health,
    }


@router.post("")
def update(body: Change, user: dict = CurrentOwner):
    try:
        return model_gateway.change(user["company_id"], body.action, body.preset)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/compare")
def compare(body: Trial, user: dict = CurrentOwner):
    call = _owned_call(body.call_id, user)
    rows = review.reviewed_segments(call, _segments(body.call_id))
    if not rows:
        raise HTTPException(422, "Choose a recording with a transcript.")
    segments = rows
    workspace = company.get_company(user["company_id"])

    def run(preset):
        started = monotonic()
        task = preset.task(body.task)
        used_model = model_gateway.model_name(body.task, task)
        used_provider = "local" if task.provider == "local" else task.endpoint or "hosted"
        try:
            if task.enabled is False:
                raise model_gateway.ModelError("This task is disabled in the preset.")
            if body.task == "analysis":
                result = analyzer.analyze_call(segments, workspace, preset, isolated=True)
                used_model = result.get("analysis_model_used") or used_model
                used_provider = result.get("analysis_provider_used") or used_provider
                output = {key: result.get(key) for key in ("summary", "findings", "finding_labels", "classifications", "purpose", "localized")}
            elif body.task == "assistant":
                record = assistant.call_record(call, "C1")
                output = model_gateway.complete("assistant", task, [
                    {"role": "system", "content": assistant.focus_instructions(task)},
                    {"role": "user", "content": "What is the final status and what was confirmed?\n" + json.dumps(record, ensure_ascii=False)},
                ]).get("content")
            else:
                output = analyzer.transform(body.task, task, segments)
            error = None
        except (analyzer.AnalysisError, model_gateway.ModelError) as exc:
            output, error = None, str(exc)
        return {"name": preset.name, "model": used_model, "provider": used_provider,
                "instructions": task.instructions, "seconds": round(monotonic() - started, 2), "output": output, "error": error}

    with ThreadPoolExecutor(max_workers=2) as pool:
        current = pool.submit(run, model_gateway.active(workspace))
        candidate = pool.submit(run, body.preset)
        return {"current": current.result(), "candidate": candidate.result()}

