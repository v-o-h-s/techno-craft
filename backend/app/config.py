from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", ".env.local"), extra="ignore")

    supabase_url: str
    supabase_key: str
    audio_bucket: str = "call-audio"

    jwt_secret: str
    jwt_ttl_hours: int = 72
    cookie_name: str = "spectral_token"

    # Speech-to-text: "openrouter" (Gemini via OpenRouter), "mock", or "http" once
    # the trained model's container is ready.
    stt_provider: str = "mock"
    stt_url: str = "http://localhost:9000/transcribe"
    stt_timeout_s: float = 600
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_api_key: str = ""
    openrouter_stt_model: str = "google/gemini-3-flash-preview"

    # Analysis and assistant use an OpenAI-compatible chat endpoint.
    llm_base_url: str = "http://localhost:20128/v1"
    llm_api_key: str
    llm_model: str = "ag/gemini-3.8-flash"
    llm_timeout_s: float = 180
    llm_correct_asr: bool = False
    # Assistant chat; empty means llm_model.
    assistant_model: str = ""

    # Embeddings for the assistant's semantic search (Voyage AI). Empty key disables them.
    voyage_api_key: str = ""
    voyage_model: str = "voyage-4"

    max_upload_mb: int = 100
    max_upload_total_mb: int = 500
    max_files_per_upload: int = 200
    worker_concurrency: int = 4
    # Local development only: lets webhooks target http:// and localhost/private addresses.
    webhook_allow_private: bool = False
    cors_origins: str = "http://localhost:3000"


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
