import re
import uuid

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field, field_validator

from app.config import get_settings
from app.db import get_db
from app.security import CurrentMember, CurrentUser
from app.services import analysis_policy, audio
from app.services import company as companies

router = APIRouter(prefix="/api/company", tags=["company"])

KEY_RE = re.compile(r"^[a-z0-9_]{1,40}$")
MAX_LOGO = 2 * 1024 * 1024
# Raster only: an SVG served from our origin could carry script.
LOGO_TYPES = {b"\x89PNG": ("png", "image/png"), b"\xff\xd8\xff": ("jpg", "image/jpeg"), b"RIFF": ("webp", "image/webp")}


class Category(BaseModel):
    key: str
    label: str | None = Field(default=None, max_length=40)

    @field_validator("key")
    @classmethod
    def _key(cls, v: str) -> str:
        if not KEY_RE.match(v):
            raise ValueError("Category keys use lowercase letters, digits and '_'.")
        return v


class CompanyIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    industry: str = companies.DEFAULT_INDUSTRY
    country: str | None = Field(default=None, max_length=60)
    languages: list[str] = Field(default_factory=lambda: list(companies.DEFAULT_LANGUAGES), max_length=8)
    description: str | None = Field(default=None, max_length=500)
    support_line: str | None = Field(default=None, max_length=40)
    categories: list[Category] | None = Field(default=None, max_length=30)

    @field_validator("industry")
    @classmethod
    def _industry(cls, v: str) -> str:
        if v not in companies.INDUSTRIES:
            raise ValueError("Unknown industry.")
        return v

    @field_validator("languages")
    @classmethod
    def _languages(cls, v: list[str]) -> list[str]:
        return [x.strip().lower()[:20] for x in v if x.strip()]

    def row(self) -> dict:
        data = self.model_dump()
        for k in ("name", "country", "description", "support_line"):
            if isinstance(data[k], str):
                data[k] = data[k].strip() or None
        if not data["name"]:
            raise HTTPException(422, "Company name is required.")
        cats = data["categories"] or companies.preset_categories(data["industry"])
        seen, clean = set(), []
        for c in cats:
            if c["key"] in seen:
                continue
            seen.add(c["key"])
            clean.append({k: v for k, v in c.items() if v})
        data["categories"] = clean
        return data


def public(company: dict) -> dict:
    out = {k: v for k, v in company.items() if k != "logo_path"}
    out["has_logo"] = bool(company.get("logo_path"))
    # Changes with every upload, so the client can cache-bust the logo URL.
    out["logo_version"] = (company.get("logo_path") or "").rsplit("/", 1)[-1] or None
    out["categories"] = companies.categories(company)
    return out


def _owner(user: dict) -> None:
    if user.get("company_role") != "owner":
        raise HTTPException(403, "Only the company owner can change these settings.")


@router.get("/presets")
def presets(user: dict = CurrentUser):
    return {
        "default_industry": companies.DEFAULT_INDUSTRY,
        "default_languages": companies.DEFAULT_LANGUAGES,
        "languages": list(companies.LANGUAGE_LABELS),
        "industries": [{"key": k, "categories": [c["key"] for c in companies.preset_categories(k)]} for k in companies.INDUSTRIES],
    }


@router.post("")
def create_company(body: CompanyIn, user: dict = CurrentUser):
    """Onboarding: the first user creates the workspace and becomes its owner."""
    if user.get("company_id"):
        raise HTTPException(409, "You already belong to a company.")
    db = get_db()
    company = db.table("companies").insert({**body.row(), "owner_id": user["id"]}).execute().data[0]
    db.table("app_users").update({"company_id": company["id"], "company_role": "owner"}).eq("id", user["id"]).execute()
    # Calls uploaded before workspaces existed move into the new company.
    db.table("calls").update({"company_id": company["id"]}).eq("user_id", user["id"]).is_("company_id", "null").execute()
    return public(company)


@router.get("")
def get_company(user: dict = CurrentMember):
    return public(companies.get_company(user["company_id"]))


@router.patch("")
def update_company(body: CompanyIn, user: dict = CurrentMember):
    _owner(user)
    company = get_db().table("companies").update(body.row()).eq("id", user["company_id"]).execute().data[0]
    return public(company)


@router.get("/analysis")
def get_analysis_policy(user: dict = CurrentMember):
    return analysis_policy.load({"id": user["company_id"]})


@router.put("/analysis")
def update_analysis_policy(body: analysis_policy.Policy, user: dict = CurrentMember):
    _owner(user)
    analysis_policy.save(user["company_id"], body)
    return body


@router.post("/logo")
async def upload_logo(file: UploadFile = File(...), user: dict = CurrentMember):
    _owner(user)
    data = await audio.read_capped(file, MAX_LOGO)
    if data is None:
        raise HTTPException(413, "The logo must be 2 MB or smaller.")
    kind = next((v for magic, v in LOGO_TYPES.items() if data.startswith(magic)), None)
    if not kind or (kind[0] == "webp" and data[8:12] != b"WEBP"):
        raise HTTPException(400, "Use a PNG, JPEG or WebP image.")
    s, db = get_settings(), get_db()
    company = companies.get_company(user["company_id"])
    path = f"{company['id']}/logo-{uuid.uuid4().hex[:8]}.{kind[0]}"
    db.storage.from_(s.audio_bucket).upload(path, data, {"content-type": kind[1]})
    if company.get("logo_path"):
        db.storage.from_(s.audio_bucket).remove([company["logo_path"]])
    company = db.table("companies").update({"logo_path": path}).eq("id", company["id"]).execute().data[0]
    return public(company)


@router.delete("/logo")
def delete_logo(user: dict = CurrentMember):
    _owner(user)
    db, company = get_db(), companies.get_company(user["company_id"])
    if company.get("logo_path"):
        db.storage.from_(get_settings().audio_bucket).remove([company["logo_path"]])
    company = db.table("companies").update({"logo_path": None}).eq("id", company["id"]).execute().data[0]
    return public(company)


@router.get("/logo")
def logo(user: dict = CurrentMember):
    company = companies.get_company(user["company_id"])
    if not company or not company.get("logo_path"):
        raise HTTPException(404, "No logo")
    data = get_db().storage.from_(get_settings().audio_bucket).download(company["logo_path"])
    ext = company["logo_path"].rsplit(".", 1)[-1]
    mime = {"png": "image/png", "jpg": "image/jpeg", "webp": "image/webp"}[ext]
    return Response(data, media_type=mime, headers={"Cache-Control": "private, max-age=3600", "X-Content-Type-Options": "nosniff"})
