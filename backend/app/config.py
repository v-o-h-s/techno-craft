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

    # Speech-to-text: "http" (the team's fine-tuned ASR service) or "mock".
    stt_provider: str = "mock"
    stt_url: str = "http://localhost:9000/transcribe"
    stt_timeout_s: float = 600

    # Analysis and assistant use an OpenAI-compatible chat endpoint serving Gemma
    # (hosted, or local through Ollama / vLLM / llama.cpp).
    llm_base_url: str = "https://openrouter.ai/api/v1"
    llm_api_key: str
    llm_model: str = "google/gemma-4-31b-it"
    # Optional second endpoint tried when the first one is rate-limited or down.
    fallback_llm_base_url: str = ""
    fallback_llm_api_key: str = ""
    fallback_llm_model: str = ""
    llm_timeout_s: float = 180
    llm_correct_asr: bool = False
    # Assistant chat; empty means llm_model.
    assistant_model: str = ""

    # Embeddings for the assistant's semantic search, from an OpenAI-compatible /embeddings
    # endpoint (e.g. Ollama). Qwen3-Embedding-0.6B is open-weight and outputs 1024 dimensions,
    # matching the call_embeddings table. Empty base URL disables semantic search.
    embedding_base_url: str = ""
    embedding_api_key: str = ""
    embedding_model: str = "qwen3-embedding:0.6b"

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
