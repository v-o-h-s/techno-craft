from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    supabase_url: str
    supabase_key: str
    audio_bucket: str = "call-audio"

    jwt_secret: str
    jwt_ttl_hours: int = 72
    cookie_name: str = "spectral_token"

    # Speech-to-text: "mock" until the trained model's container is ready, then "http".
    stt_provider: str = "mock"
    stt_url: str = "http://localhost:9000/transcribe"
    stt_timeout_s: float = 600

    # Analysis LLM, reached through 9router's OpenAI-compatible endpoint.
    llm_base_url: str = "http://localhost:20128/v1"
    llm_api_key: str
    llm_model: str = "ag/gemini-3.8-flash"
    llm_timeout_s: float = 180

    max_upload_mb: int = 100
    worker_concurrency: int = 4
    cors_origins: str = "http://localhost:3000"


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
