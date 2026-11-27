import re

from fastapi import APIRouter, HTTPException, Response, status
from pydantic import BaseModel, Field

from app.config import get_settings
from app.db import get_db
from app.routers.company import public
from app.services import company as companies
from app.security import CurrentUser, create_token, hash_password, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])

USERNAME_RE = re.compile(r"^[a-zA-Z0-9_.-]{3,32}$")


class Credentials(BaseModel):
    username: str = Field(min_length=3, max_length=32)
    password: str = Field(min_length=6, max_length=128)


class Register(Credentials):
    full_name: str | None = Field(default=None, max_length=80)


def _session(response: Response, user: dict) -> dict:
    s = get_settings()
    token = create_token(user["id"])
    response.set_cookie(
        s.cookie_name, token, httponly=True, samesite="lax", max_age=s.jwt_ttl_hours * 3600, path="/"
    )
    return {"access_token": token, "user": {k: user.get(k) for k in ("id", "username", "full_name", "role", "company_id")}}


@router.post("/register")
def register(body: Register, response: Response):
    if not USERNAME_RE.match(body.username):
        raise HTTPException(400, "Username may only contain letters, digits, '.', '_' and '-'.")
    db = get_db()
    if db.table("app_users").select("id").eq("username", body.username).execute().data:
        raise HTTPException(status.HTTP_409_CONFLICT, "That username is already taken.")
    user = (
        db.table("app_users")
        .insert(
            {
                "username": body.username,
                "password_hash": hash_password(body.password),
                "full_name": body.full_name or body.username,
                "role": "supervisor",
            }
        )
        .execute()
        .data[0]
    )
    return _session(response, user)


@router.post("/login")
def login(body: Credentials, response: Response):
    rows = get_db().table("app_users").select("*").eq("username", body.username).limit(1).execute().data
    if not rows or not verify_password(body.password, rows[0]["password_hash"]):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong username or password.")
    return _session(response, rows[0])


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(get_settings().cookie_name, path="/")
    return {"ok": True}


@router.get("/me")
def me(user: dict = CurrentUser):
    """The user plus their company; `company` is null until onboarding is done."""
    company = companies.get_company(user.get("company_id"))
    return {**user, "company": public(company) if company else None}
