from functools import lru_cache

from supabase import Client, create_client

from app.config import get_settings


@lru_cache
def get_db() -> Client:
    s = get_settings()
    return create_client(s.supabase_url, s.supabase_key)


def download_audio(path: str) -> bytes:
    """Downloads from the audio bucket, retrying once: the shared HTTP/2 connection to
    Supabase sometimes drops (Server disconnected / read timeout) after sitting idle."""
    import httpx

    bucket = get_db().storage.from_(get_settings().audio_bucket)
    try:
        return bucket.download(path)
    except httpx.TransportError:
        return bucket.download(path)
