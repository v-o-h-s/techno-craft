"""Upload checks for call recordings. Only metadata is read; audio is never modified."""

import io
import json
import os
import shutil
import subprocess
import tempfile

from fastapi import UploadFile
from mutagen.aac import AAC
from mutagen.flac import FLAC
from mutagen.mp3 import MP3
from mutagen.mp4 import MP4
from mutagen.oggopus import OggOpus
from mutagen.oggvorbis import OggVorbis
from mutagen.wave import WAVE

ALLOWED_EXT = {".mp3", ".wav", ".m4a", ".ogg", ".opus", ".flac", ".aac", ".webm", ".amr", ".3gp", ".wma", ".mp4"}
# Containers mutagen can't read headers for; accepted on extension alone when ffprobe is missing.
UNPARSEABLE_OK = {".webm", ".amr", ".3gp"}
MIME = {".mp3": "audio/mpeg", ".wav": "audio/wav", ".m4a": "audio/mp4", ".ogg": "audio/ogg", ".opus": "audio/ogg",
        ".flac": "audio/flac", ".aac": "audio/aac", ".webm": "audio/webm", ".amr": "audio/amr", ".3gp": "audio/3gpp",
        ".wma": "audio/x-ms-wma", ".mp4": "audio/mp4"}


async def read_capped(f: UploadFile, max_bytes: int) -> bytes | None:
    """Reads in chunks and gives up (None) as soon as the file exceeds max_bytes."""
    buf = bytearray()
    while chunk := await f.read(1024 * 1024):
        buf += chunk
        if len(buf) > max_bytes:
            return None
    return bytes(buf)


def validate(name: str, data: bytes, max_bytes: int) -> tuple[str | None, float | None]:
    """Returns (error, duration); error is None when the file can be processed."""
    ext = os.path.splitext(name)[1].lower()
    if ext not in ALLOWED_EXT:
        return f"Unsupported format '{ext or 'none'}'. Use MP3, WAV, M4A, OGG, FLAC, AAC, WEBM or AMR.", None
    if not data:
        return "The file is empty.", None
    if len(data) > max_bytes:
        return f"File is larger than {max_bytes // (1024 * 1024)} MB.", None
    duration = audio_duration(data, name)
    if duration is None and ext not in UNPARSEABLE_OK:
        return "The file could not be read as audio (corrupted or mislabelled).", None
    if duration is not None and duration < 1:
        return "Recording is shorter than one second.", duration
    return None, duration


def audio_duration(audio: bytes, filename: str = "") -> float | None:
    """Duration in seconds, or None if the bytes aren't decodable audio.

    Only reads metadata; the audio itself is never modified. ffprobe is preferred
    because it measures VBR MP3s without a Xing header correctly (mutagen guesses
    from the first frame's bitrate) and handles WEBM/AMR; mutagen is the fallback.
    """
    return _ffprobe_duration(audio) if shutil.which("ffprobe") else _mutagen_duration(audio, filename)


FFPROBE_FORMATS = "mp3,wav,flac,ogg,mov,mp4,m4a,3gp,matroska,webm,aac,amr,asf"


def _ffprobe_duration(audio: bytes) -> float | None:
    with tempfile.NamedTemporaryFile() as tmp:
        tmp.write(audio)
        tmp.flush()
        try:
            # Uploads are untrusted: a playlist (HLS, concat) disguised as audio could
            # make ffprobe fetch URLs or read other local files. Only the temp file
            # itself, and only real audio container demuxers, are allowed.
            out = subprocess.run(
                ["ffprobe", "-v", "error",
                 "-protocol_whitelist", "file",
                 "-format_whitelist", FFPROBE_FORMATS,
                 "-show_entries", "format=duration:stream=codec_type",
                 "-of", "json", tmp.name],
                capture_output=True, timeout=30, check=False,
            )
            info = json.loads(out.stdout or b"{}")
        except (subprocess.SubprocessError, ValueError):
            return None
    if not any(s.get("codec_type") == "audio" for s in info.get("streams", [])):
        return None
    try:
        return round(float(info["format"]["duration"]), 2)
    except (KeyError, TypeError, ValueError):
        return None


# mutagen.File() can't sniff in-memory tagless files, so try readers by extension.
_MUTAGEN_BY_EXT = {
    ".mp3": MP3, ".wav": WAVE, ".flac": FLAC, ".ogg": OggVorbis, ".opus": OggOpus,
    ".m4a": MP4, ".mp4": MP4, ".aac": AAC,
}


def _mutagen_duration(audio: bytes, filename: str) -> float | None:
    ext = os.path.splitext(filename)[1].lower()
    readers = [_MUTAGEN_BY_EXT[ext]] if ext in _MUTAGEN_BY_EXT else list(dict.fromkeys(_MUTAGEN_BY_EXT.values()))
    for reader in readers:
        try:
            length = reader(io.BytesIO(audio)).info.length
            if length:
                return round(float(length), 2)
        except Exception:
            continue
    return None
