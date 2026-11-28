import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.routers import analytics, assistant, auth, calls, company, dev, developer, public_api

logging.basicConfig(level=logging.INFO)

app = FastAPI(title="Spectral API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in get_settings().cors_origins.split(",")],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for r in (auth.router, company.router, calls.router, analytics.router, assistant.router, dev.router, developer.router, public_api.router):
    app.include_router(r)


@app.middleware("http")
async def limit_body_size(request: Request, call_next):
    """Refuse oversized uploads before the multipart body is parsed."""
    limit = get_settings().max_upload_total_mb * 1024 * 1024 + 1024 * 1024  # + form overhead
    length = request.headers.get("content-length")
    if request.method == "POST" and length and length.isdigit() and int(length) > limit:
        return JSONResponse({"detail": f"Upload too large (max {get_settings().max_upload_total_mb} MB per upload)."}, status_code=413)
    return await call_next(request)


@app.get("/api/health")
def health():
    s = get_settings()
    stt_model = s.openrouter_stt_model if s.stt_provider == "openrouter" else None
    return {"ok": True, "stt_provider": s.stt_provider, "stt_model": stt_model, "llm_model": s.llm_model}
