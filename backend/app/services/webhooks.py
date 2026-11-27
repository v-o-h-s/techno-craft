"""Outgoing webhooks: tell a company's systems when a call finishes processing.

Each request carries `Spectral-Signature: t=<unix>,v1=<hex>` where v1 is
HMAC-SHA256(secret, f"{t}.{raw body}"), so receivers can check it came from us.
"""

import hashlib
import hmac
import ipaddress
import json
import logging
import secrets
import socket
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from urllib.parse import urlparse

import httpx

from app.config import get_settings
from app.db import get_db
from app.services import company as companies
from app.services.public import CALL_COLUMNS, call_resource, transcript_resource

log = logging.getLogger("spectral.webhooks")
_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="spectral-webhook")

EVENTS = {"done": "call.completed", "failed": "call.failed"}
RETRY_DELAYS = (2, 10)  # seconds before the 2nd and 3rd attempts


class WebhookURLError(ValueError):
    pass


def new_secret() -> str:
    return "whsec_" + secrets.token_urlsafe(32)


def sign(secret: str, timestamp: int, body: bytes) -> str:
    return hmac.new(secret.encode(), f"{timestamp}.".encode() + body, hashlib.sha256).hexdigest()


def check_url(url: str) -> str:
    """Rejects URLs that would make the server call itself or the internal network."""
    _resolve(url)
    return url


def _resolve(url: str) -> str | None:
    """Validates the URL and returns the public IP to connect to (None when private targets are allowed).

    Delivery connects to this exact IP so a DNS answer can't change between the check and the request.
    """
    u = urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise WebhookURLError("Use a full http(s):// URL.")
    if get_settings().webhook_allow_private:
        return None
    if u.scheme != "https":
        raise WebhookURLError("Webhook URLs must use https://.")
    try:
        infos = socket.getaddrinfo(u.hostname, u.port or 443, proto=socket.IPPROTO_TCP)
    except socket.gaierror:
        raise WebhookURLError("That host name does not resolve.")
    ips = [ipaddress.ip_address(info[4][0]) for info in infos]
    if not ips or any(not ip.is_global for ip in ips):
        raise WebhookURLError("Webhook URLs must point to a public address.")
    return str(ips[0])


def _pinned(url: str, ip: str | None) -> tuple[str, dict, dict]:
    """The URL rewritten to the validated IP, plus the Host header and TLS SNI for the real name."""
    if ip is None:
        return url, {}, {}
    u = urlparse(url)
    host = f"[{ip}]" if ":" in ip else ip
    netloc = f"{host}:{u.port}" if u.port else host
    return u._replace(netloc=netloc).geturl(), {"Host": u.netloc.rsplit("@", 1)[-1]}, {"sni_hostname": u.hostname}


def notify_call(call_id: str) -> None:
    """Queues the call.completed / call.failed event for the call's company, if it has a webhook."""
    _executor.submit(_notify, call_id)


def _notify(call_id: str) -> None:
    try:
        rows = get_db().table("calls").select(CALL_COLUMNS).eq("id", call_id).limit(1).execute().data
        if not rows or rows[0]["status"] not in EVENTS:
            return
        call = rows[0]
        company = companies.get_company(call["company_id"])
        if not company or not company.get("webhook_url"):
            return
        data = call_resource(call, company)
        if call["status"] == "done":
            segs = get_db().table("segments").select("*").eq("call_id", call_id).order("idx").execute().data
            data["transcript"] = transcript_resource(call, segs)
        deliver(company, EVENTS[call["status"]], data, call_id=call_id)
    except Exception:
        log.exception("webhook for call %s crashed", call_id)


def deliver(company: dict, event: str, data: dict, call_id: str | None = None, retries: bool = True) -> dict:
    """Sends one event, retrying on network errors and 5xx/429, and logs the outcome."""
    url, secret = company["webhook_url"], company["webhook_secret"]
    payload = {
        "id": f"evt_{uuid.uuid4().hex}",
        "type": event,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "data": data,
    }
    body = json.dumps(payload, ensure_ascii=False, default=str).encode()
    attempts, status_code, error = 0, None, None
    started = time.monotonic()
    for delay in (0, *RETRY_DELAYS) if retries else (0,):
        time.sleep(delay)
        attempts += 1
        status_code, error = None, None
        try:
            target, host_header, extensions = _pinned(url, _resolve(url))
            ts = int(time.time())
            with httpx.Client(timeout=10, follow_redirects=False) as client:
                r = client.post(
                    target,
                    content=body,
                    extensions=extensions,
                    headers={
                        **host_header,
                        "Content-Type": "application/json",
                        "User-Agent": "Spectral-Webhooks/1.0",
                        "Spectral-Event": event,
                        "Spectral-Signature": f"t={ts},v1={sign(secret, ts, body)}",
                    },
                )
            status_code = r.status_code
            if 200 <= r.status_code < 300:
                break
            error = f"Receiver answered HTTP {r.status_code}"
            if r.status_code < 500 and r.status_code != 429:
                break
        except WebhookURLError as e:
            error = str(e)
            break
        except httpx.HTTPError as e:
            error = f"Could not reach the receiver: {type(e).__name__}"
    row = {
        "company_id": company["id"],
        "call_id": call_id,
        "event": event,
        "url": url,
        "status_code": status_code,
        "error": error,
        "attempts": attempts,
        "duration_ms": int((time.monotonic() - started) * 1000),
    }
    get_db().table("webhook_deliveries").insert(row).execute()
    return row
