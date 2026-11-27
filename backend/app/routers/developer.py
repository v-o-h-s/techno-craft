"""Dashboard side of the public API: the company owner manages API keys and the webhook."""

from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.db import get_db
from app.security import API_KEY_PREFIX, CurrentOwner, hash_api_key, new_api_key
from app.services import company as companies
from app.services import webhooks

router = APIRouter(prefix="/api/developer", tags=["developer"])

KEY_COLUMNS = "id, name, prefix, created_at, last_used_at"
MAX_KEYS = 10


class KeyIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)


class WebhookIn(BaseModel):
    url: str = Field(min_length=1, max_length=500)


def _active_keys(company_id: str) -> list[dict]:
    return (
        get_db().table("api_keys").select(KEY_COLUMNS)
        .eq("company_id", company_id).is_("revoked_at", "null").order("created_at", desc=True).execute().data
    )


@router.get("/keys")
def list_keys(user: dict = CurrentOwner):
    return _active_keys(user["company_id"])


@router.post("/keys")
def create_key(body: KeyIn, user: dict = CurrentOwner):
    """Returns the full key once; afterwards only its prefix is shown."""
    if len(_active_keys(user["company_id"])) >= MAX_KEYS:
        raise HTTPException(409, f"A company can have at most {MAX_KEYS} active keys. Revoke one first.")
    key = new_api_key()
    row = (
        get_db().table("api_keys")
        .insert({
            "company_id": user["company_id"],
            "name": body.name.strip(),
            "prefix": key[: len(API_KEY_PREFIX) + 6],
            "key_hash": hash_api_key(key),
            "created_by": user["id"],
        })
        .execute().data[0]
    )
    return {**{k: row[k] for k in KEY_COLUMNS.split(", ")}, "key": key}


@router.delete("/keys/{key_id}")
def revoke_key(key_id: str, user: dict = CurrentOwner):
    res = (
        get_db().table("api_keys").update({"revoked_at": datetime.now(timezone.utc).isoformat()})
        .eq("id", key_id).eq("company_id", user["company_id"]).is_("revoked_at", "null").execute()
    )
    if not res.data:
        raise HTTPException(404, "Key not found")
    return {"ok": True}


def _webhook(company: dict) -> dict:
    deliveries = (
        get_db().table("webhook_deliveries").select("id, call_id, event, status_code, error, attempts, duration_ms, created_at")
        .eq("company_id", company["id"]).order("created_at", desc=True).limit(20).execute().data
    )
    return {"url": company.get("webhook_url"), "secret": company.get("webhook_secret"), "deliveries": deliveries}


@router.get("/webhook")
def get_webhook(user: dict = CurrentOwner):
    return _webhook(companies.get_company(user["company_id"]))


@router.put("/webhook")
def set_webhook(body: WebhookIn, user: dict = CurrentOwner):
    try:
        url = webhooks.check_url(body.url.strip())
    except webhooks.WebhookURLError as e:
        raise HTTPException(422, str(e))
    company = companies.get_company(user["company_id"])
    patch = {"webhook_url": url}
    if not company.get("webhook_secret"):
        patch["webhook_secret"] = webhooks.new_secret()
    get_db().table("companies").update(patch).eq("id", company["id"]).execute()
    return _webhook({**company, **patch})


@router.delete("/webhook")
def delete_webhook(user: dict = CurrentOwner):
    get_db().table("companies").update({"webhook_url": None, "webhook_secret": None}).eq("id", user["company_id"]).execute()
    return {"ok": True}


@router.post("/webhook/rotate")
def rotate_secret(user: dict = CurrentOwner):
    company = companies.get_company(user["company_id"])
    if not company.get("webhook_url"):
        raise HTTPException(409, "Set a webhook URL first.")
    patch = {"webhook_secret": webhooks.new_secret()}
    get_db().table("companies").update(patch).eq("id", company["id"]).execute()
    return _webhook({**company, **patch})


@router.post("/webhook/test")
def test_webhook(user: dict = CurrentOwner):
    """Sends a `ping` event right away (no retries) and reports what the receiver answered."""
    company = companies.get_company(user["company_id"])
    if not company.get("webhook_url"):
        raise HTTPException(409, "Set a webhook URL first.")
    return webhooks.deliver(company, "ping", {"message": "Webhook is set up correctly.", "company": company["name"]}, retries=False)
