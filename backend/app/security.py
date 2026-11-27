import hashlib
import secrets
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request, status

from app.config import get_settings
from app.db import get_db


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str) -> bool:
    return bcrypt.checkpw(password.encode(), password_hash.encode())


def create_token(user_id: str) -> str:
    s = get_settings()
    now = datetime.now(timezone.utc)
    payload = {"sub": user_id, "iat": now, "exp": now + timedelta(hours=s.jwt_ttl_hours)}
    return jwt.encode(payload, s.jwt_secret, algorithm="HS256")


def _token_from_request(request: Request) -> str | None:
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:]
    return request.cookies.get(get_settings().cookie_name)


def current_user(request: Request) -> dict:
    token = _token_from_request(request)
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    try:
        payload = jwt.decode(token, get_settings().jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired session")
    res = (
        get_db()
        .table("app_users")
        .select("id, username, full_name, role, created_at, company_id, company_role")
        .eq("id", payload["sub"])
        .limit(1)
        .execute()
    )
    if not res.data:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User no longer exists")
    return res.data[0]


CurrentUser = Depends(current_user)


def current_member(user: dict = CurrentUser) -> dict:
    """A signed-in user who has finished onboarding, i.e. belongs to a company."""
    if not user.get("company_id"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Create your company first.")
    return user


CurrentMember = Depends(current_member)


def current_owner(user: dict = CurrentMember) -> dict:
    if user.get("company_role") != "owner":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the company owner can manage this.")
    return user


CurrentOwner = Depends(current_owner)


# API keys let a company's own systems (telephony, CRM) call the public /v1 API.
# Only a SHA-256 of the key is stored; the key itself is shown once at creation.
API_KEY_PREFIX = "spk_"


def new_api_key() -> str:
    return API_KEY_PREFIX + secrets.token_urlsafe(32)


def hash_api_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def api_client(request: Request) -> dict:
    auth = request.headers.get("authorization", "")
    key = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
    if not key.startswith(API_KEY_PREFIX):
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Missing API key. Send it as 'Authorization: Bearer spk_...'.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    db = get_db()
    rows = (
        db.table("api_keys")
        .select("id, company_id, created_by, last_used_at")
        .eq("key_hash", hash_api_key(key))
        .is_("revoked_at", "null")
        .limit(1)
        .execute()
        .data
    )
    if not rows:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or revoked API key.", headers={"WWW-Authenticate": "Bearer"})
    k = rows[0]
    now = datetime.now(timezone.utc)
    last = k["last_used_at"]
    if not last or now - datetime.fromisoformat(last) > timedelta(minutes=1):
        db.table("api_keys").update({"last_used_at": now.isoformat()}).eq("id", k["id"]).execute()
    # Calls created through the API are attributed to the user who created the key.
    return {"key_id": k["id"], "company_id": k["company_id"], "user_id": k["created_by"]}


ApiClient = Depends(api_client)
