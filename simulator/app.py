# /// script
# requires-python = ">=3.11"
# dependencies = ["fastapi", "uvicorn", "httpx", "python-multipart"]
# ///
"""SONELGAZ 3303 call-center simulator: a stand-in for the company's phone system (PBX).

It shows how a real PBX would integrate with Spectral:
  1. when a call ends, upload the recording to Spectral       -> send_recording()
  2. Spectral calls our webhook when the analysis is ready     -> verify_webhook()
Everything else in this file is the demo UI and its bookkeeping.

Run:  uv run simulator/app.py        then open http://localhost:8766
"""

import hashlib
import hmac
import json
import time
from datetime import datetime
from pathlib import Path

import httpx
import uvicorn
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

HERE = Path(__file__).parent
CONFIG_FILE = HERE / "config.local.json"  # git-ignored: holds the API key and signing secret
PORT = 8766


# ─────────────────────────────────────────────────────────────────────────────
#  THE INTEGRATION — this is all a real phone system needs to add.
# ─────────────────────────────────────────────────────────────────────────────

def send_recording(spectral_url: str, api_key: str, filename: str, audio: bytes, call_id: str) -> httpx.Response:
    """Called by the PBX when a call ends. Spectral answers 202 at once and processes in the background."""
    return httpx.post(
        f"{spectral_url}/v1/calls",
        headers={"Authorization": f"Bearer {api_key}"},
        files={"file": (filename, audio, "audio/mpeg")},
        data={"external_id": call_id},  # our own call ID; re-sending it never creates a duplicate
        timeout=60,
    )


def verify_webhook(raw_body: bytes, signature_header: str, secret: str, tolerance_s: int = 300) -> bool:
    """True when the request really comes from Spectral (HMAC-SHA256 over "<t>.<body>") and is recent."""
    try:
        parts = dict(p.split("=", 1) for p in signature_header.split(","))
        ts = int(parts["t"])
    except (KeyError, ValueError):
        return False
    if abs(time.time() - ts) > tolerance_s:
        return False  # replayed or very late
    expected = hmac.new(secret.encode(), f"{ts}.".encode() + raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, parts.get("v1", ""))


# ─────────────────────────────────────────────────────────────────────────────
#  Demo app
# ─────────────────────────────────────────────────────────────────────────────

SAMPLES = [
    {"id": "gas-bill-complaint", "caller": "Karim B.", "city": "Alger", "number": "+213 5•• •• •• 41",
     "topic": "Gas bill doubled this quarter"},
    {"id": "gas-leak", "caller": "Amina H.", "city": "Blida", "number": "+213 6•• •• •• 07",
     "topic": "Smell of gas in the stairwell"},
    {"id": "power-outage", "caller": "Yacine M.", "city": "Oran", "number": "+213 7•• •• •• 93",
     "topic": "Whole neighbourhood without power"},
    {"id": "new-connection", "caller": "Sara K.", "city": "Sétif", "number": "+213 5•• •• •• 18",
     "topic": "New connection for a house"},
    {"id": "payment-not-registered", "caller": "Mourad T.", "city": "Constantine", "number": "+213 6•• •• •• 65",
     "topic": "Paid online, bill still unpaid"},
]

app = FastAPI(title="Spectral PBX simulator")
app.mount("/samples", StaticFiles(directory=HERE / "samples"), name="samples")

calls: dict[str, dict] = {}  # by our call ID (external_id on the Spectral side)
log: list[dict] = []         # every HTTP exchange with Spectral, newest last
counter = {"n": 0}


class Config(BaseModel):
    spectral_url: str = "http://localhost:8000"
    api_key: str = ""
    webhook_secret: str = ""


def load_config() -> Config:
    return Config(**json.loads(CONFIG_FILE.read_text())) if CONFIG_FILE.exists() else Config()


def mask(v: str) -> str:
    return f"{v[:10]}…{v[-4:]}" if len(v) > 16 else ("•" * len(v))


def now() -> str:
    return datetime.now().strftime("%H:%M:%S")


def add_log(direction: str, title: str, request: dict, response: dict | None = None, ok: bool = True) -> None:
    log.append({"id": len(log), "at": now(), "direction": direction, "title": title,
                "request": request, "response": response, "ok": ok})


def step(call: dict, label: str, state: str = "done", detail: str | None = None) -> None:
    call["steps"].append({"at": now(), "label": label, "state": state, "detail": detail})


@app.get("/")
def index():
    return FileResponse(HERE / "index.html")


@app.get("/api/integration-code")
def integration_code():
    """The integration section of this file, shown on the "How to integrate" tab."""
    src = Path(__file__).read_text()
    start = src.index("def send_recording")
    end = src.index("# ─", start)
    return {"code": src[start:end].rstrip()}


@app.get("/api/samples")
def samples():
    return SAMPLES


@app.get("/api/config")
def get_config():
    c = load_config()
    return {"spectral_url": c.spectral_url, "api_key": mask(c.api_key) if c.api_key else "",
            "webhook_secret": mask(c.webhook_secret) if c.webhook_secret else "",
            "webhook_url": f"http://localhost:{PORT}/webhook"}


@app.post("/api/config")
def set_config(body: Config):
    old = load_config()
    # Masked values coming back from the form mean "keep what we have".
    merged = Config(
        spectral_url=body.spectral_url.rstrip("/") or old.spectral_url,
        api_key=old.api_key if "…" in body.api_key or set(body.api_key) == {"•"} else body.api_key.strip(),
        webhook_secret=old.webhook_secret if "…" in body.webhook_secret or set(body.webhook_secret) == {"•"} else body.webhook_secret.strip(),
    )
    CONFIG_FILE.write_text(merged.model_dump_json(indent=2))
    return get_config()


@app.get("/api/state")
def state():
    return {"calls": sorted(calls.values(), key=lambda c: c["started"], reverse=True), "log": log[-60:]}


@app.post("/api/calls/{sample_id}/end")
def end_sample_call(sample_id: str):
    sample = next((s for s in SAMPLES if s["id"] == sample_id), None)
    if not sample:
        raise HTTPException(404, "Unknown sample")
    audio = (HERE / "samples" / f"{sample_id}.mp3").read_bytes()
    return _hang_up(sample, f"{sample_id}.mp3", audio)


@app.post("/api/calls/upload")
async def end_uploaded_call(file: UploadFile = File(...)):
    sample = {"id": "upload", "caller": "Unknown caller", "city": "—", "number": "+213 ••• •• •• ••",
              "topic": file.filename}
    return _hang_up(sample, file.filename or "recording.mp3", await file.read())


def _hang_up(sample: dict, filename: str, audio: bytes) -> dict:
    """The call is over: the PBX has the recording and hands it to Spectral."""
    cfg = load_config()
    counter["n"] += 1
    # Unique across restarts, so Spectral never mistakes a new call for an old one.
    call_id = f"SGZ-3303-{datetime.now():%Y%m%d-%H%M%S}-{counter['n']:03d}"
    call = {"call_id": call_id, "sample": sample, "started": time.time(), "steps": [], "spectral_id": None,
            "status": "sending", "result": None, "transcript": None}
    calls[call_id] = call
    step(call, "Call ended, recording saved", detail=f"{filename} · {len(audio) // 1024} KB")
    if not cfg.api_key:
        call["status"] = "error"
        step(call, "No API key configured", "error", "Paste a Spectral API key in Settings.")
        return call

    request = {"method": "POST", "url": f"{cfg.spectral_url}/v1/calls",
               "headers": {"Authorization": f"Bearer {mask(cfg.api_key)}"},
               "form": {"file": f"<{filename}, {len(audio)} bytes>", "external_id": call_id}}
    try:
        r = send_recording(cfg.spectral_url, cfg.api_key, filename, audio, call_id)
    except httpx.HTTPError as e:
        add_log("out", "Send recording", request, {"error": type(e).__name__}, ok=False)
        call["status"] = "error"
        step(call, "Could not reach Spectral", "error", type(e).__name__)
        return call
    body = _json(r)
    add_log("out", "Send recording", request, {"status": r.status_code, "body": body}, ok=r.status_code < 300)
    if r.status_code >= 300:
        call["status"] = "error"
        step(call, f"Spectral refused it (HTTP {r.status_code})", "error", (body or {}).get("detail") if isinstance(body, dict) else None)
        return call
    call["spectral_id"] = body["id"]
    call["status"] = "processing"
    step(call, f"Sent to Spectral (HTTP {r.status_code})", detail=f"Spectral call {body['id'][:8]}…")
    if body.get("duplicate") and body.get("status") in ("done", "failed"):
        # Spectral already had this call ID: no new webhook will come, so fetch the stored result.
        return pull(call_id)
    step(call, "Spectral is transcribing and analysing", "pending")
    return call


@app.post("/webhook")
async def webhook(request: Request):
    """What Spectral calls when a call finishes. Must answer 2xx fast, or Spectral retries."""
    raw = await request.body()
    sig = request.headers.get("spectral-signature", "")
    cfg = load_config()
    valid = bool(cfg.webhook_secret) and verify_webhook(raw, sig, cfg.webhook_secret)
    try:
        event = json.loads(raw)
    except ValueError:
        event = {"raw": raw.decode(errors="replace")}
    add_log("in", f"Webhook · {event.get('type', '?')}",
            {"method": "POST", "url": f"http://localhost:{PORT}/webhook",
             "headers": {"Spectral-Event": request.headers.get("spectral-event"), "Spectral-Signature": sig[:40] + "…"},
             "body": event},
            {"status": 200 if valid else 401, "signature_valid": valid}, ok=valid)
    if not valid:
        raise HTTPException(401, "Bad signature")

    data = event.get("data") or {}
    call = calls.get(data.get("external_id") or "")
    if call:
        _finish(call, event["type"], data, via="webhook")
    return {"ok": True}


@app.post("/api/calls/{call_id}/pull")
def pull(call_id: str):
    """The other way to get results: ask Spectral instead of waiting for the webhook."""
    call = calls.get(call_id)
    if not call or not call["spectral_id"]:
        raise HTTPException(404, "Call not sent yet")
    cfg = load_config()
    url = f"{cfg.spectral_url}/v1/calls/{call['spectral_id']}"
    r = httpx.get(url, headers={"Authorization": f"Bearer {cfg.api_key}"}, timeout=30)
    body = _json(r)
    add_log("out", "Pull result", {"method": "GET", "url": url, "headers": {"Authorization": f"Bearer {mask(cfg.api_key)}"}},
            {"status": r.status_code, "body": body}, ok=r.status_code < 300)
    if r.status_code < 300 and body.get("status") in ("done", "failed"):
        data = body
        if body["status"] == "done":
            t = httpx.get(f"{url}/transcript", headers={"Authorization": f"Bearer {cfg.api_key}"}, timeout=30)
            add_log("out", "Pull transcript", {"method": "GET", "url": f"{url}/transcript"}, {"status": t.status_code, "body": _json(t)})
            data = {**body, "transcript": _json(t)}
        _finish(call, "call.completed" if body["status"] == "done" else "call.failed", data, via="API pull")
    return call


def _finish(call: dict, event_type: str, data: dict, via: str) -> None:
    if call["status"] in ("done", "failed"):
        return
    call["steps"] = [s for s in call["steps"] if s["state"] != "pending"]
    if event_type == "call.completed":
        call["status"] = "done"
        call["result"] = data.get("analysis")
        call["transcript"] = (data.get("transcript") or {}).get("segments")
        step(call, f"Result received by {via}", detail="signature verified" if via == "webhook" else None)
        step(call, "Ticket created in the CRM")
    else:
        call["status"] = "failed"
        step(call, f"Spectral could not process it ({via})", "error", data.get("error"))


def _json(r: httpx.Response):
    try:
        return r.json()
    except ValueError:
        return r.text[:500]


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=PORT)
