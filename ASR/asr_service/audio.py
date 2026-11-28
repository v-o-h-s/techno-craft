"""Decode uploads to the checkpoint's mono 16 kHz PCM input."""

import re
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import imageio_ffmpeg
import numpy as np


SAMPLE_RATE = 16_000



class InvalidAudio(ValueError):
    pass


def decode_audio(data: bytes | bytearray, max_seconds: int, stereo: bool = False) -> np.ndarray:
    ffmpeg = shutil.which("ffmpeg") or imageio_ffmpeg.get_ffmpeg_exe()
    with TemporaryDirectory(prefix="asr-audio-") as directory:
        source = Path(directory) / "upload"
        source.write_bytes(data)
        try:
            result = subprocess.run(
                [ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "info" if stereo else "error",
                 "-protocol_whitelist", "file,pipe",
                 "-format_whitelist", "wav,mp3,flac,ogg,mov,matroska,webm,aac,aiff,amr,ac3",
                 "-i", str(source),
                 "-map", "0:a:0", "-t", str(max_seconds + 1), "-ac", "2" if stereo else "1",
                 "-ar", str(SAMPLE_RATE), "-f", "s16le", "pipe:1"],
                capture_output=True, timeout=45, check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise InvalidAudio("Audio decoding timed out.") from exc
    if result.returncode or not result.stdout:
        raise InvalidAudio("Could not decode an audio stream from the upload.")
    channels = 2 if stereo else 1
    if len(result.stdout) > max_seconds * SAMPLE_RATE * 2 * channels:
        raise InvalidAudio(f"Audio exceeds the {max_seconds}-second limit.")
    samples = np.frombuffer(result.stdout, dtype="<i2").astype(np.float32) / 32768
    if not stereo:
        return samples
    samples = samples.reshape(-1, 2)
    # Inspect the first input audio stream. A mono input is duplicated by ffmpeg.
    diagnostic = result.stderr.decode("utf-8", "replace").split("Stream mapping:", 1)[0]
    stream = next((line for line in diagnostic.splitlines() if re.search(r"Stream #0:.*Audio:", line)), "")
    return samples if re.search(r", (?:stereo|2 channels)\b", stream) else samples.mean(axis=1)
