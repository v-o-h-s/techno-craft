"""Audio preprocessing: clean the voice, then cut the call into chunks at silences.

    original upload ─ffmpeg decode→ 16 kHz mono ─ffmpeg filters→ cleaned
                                                                   │
                                     Silero VAD (speech probability per 32 ms)
                                                                   │
                                              chunks of ≤ MAX_CHUNK_S, cut at pauses

The original upload is never modified; cleaning produces a new signal with the
same length, so chunk times are valid on both. Chunks exist for models that only
take short inputs (the fine-tuned ASR): a cut always lands on a pause when the
speaker leaves one, and on the quietest moment otherwise.
"""

import io
import shutil
import subprocess
import tempfile
import threading
import time
import wave
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from app.services.audio import FFPROBE_FORMATS

SR = 16000
FRAME = 512                      # Silero's window at 16 kHz: 32 ms
FRAME_S = FRAME / SR
MODEL_PATH = Path(__file__).resolve().parent.parent / "models" / "silero_vad.onnx"

MAX_CHUNK_S = 30.0               # Whisper-style models take 30 s windows
MIN_CHUNK_S = 2.0                # avoid cutting a one-word stub off a longer chunk
HARD_GAP_S = 2.0                 # a pause this long always ends a chunk
PAD_S = 0.2                      # silence kept around each chunk so words aren't clipped
SPEECH_ON, SPEECH_OFF = 0.5, 0.35  # hysteresis on the speech probability
MIN_SPEECH_S = 0.25              # shorter blips (clicks, breaths) are not speech
MIN_SILENCE_S = 0.3              # shorter dips are inside a word or between words

# Deliberately mild: heavy denoising removes parts of speech and makes ASR worse.
BAND = "highpass=f=80,lowpass=f=7600"    # rumble, handling noise, 50 Hz hum; hiss above the speech band
DECLIP = "adeclip"                       # rebuild peaks flattened by an overdriven line (slow: only when clipped)
DENOISE = "afftdn=nr=6:nf=-50:tn=1"      # spectral denoise that tracks the noise floor; stronger settings cost words
LEVEL = "dynaudnorm=f=250:g=15:m=8:p=0.9"  # even out a quiet caller and a loud agent
TARGET_DB = -20.0                        # where loud speech frames end up, so every call reaches the model at one level
MAX_GAIN_DB = 40.0
CLIPPED_PCT = 0.05                       # share of samples at full scale above which a call counts as clipped


def filter_chain(clipped_pct: float) -> str:
    return ",".join([BAND, *([DECLIP] if clipped_pct >= CLIPPED_PCT else []), DENOISE, LEVEL])


class PreprocessError(Exception):
    pass


@dataclass
class Prepared:
    pcm: np.ndarray              # cleaned signal, float32 in [-1, 1], 16 kHz mono
    chunks: list[dict]           # [{idx, start, end, speech_sec}], seconds on the original timeline
    stats: dict = field(default_factory=dict)

    def wav(self, start: float | None = None, end: float | None = None) -> bytes:
        """The cleaned audio (or one slice of it) as 16 kHz mono 16-bit WAV."""
        a = 0 if start is None else int(start * SR)
        b = len(self.pcm) if end is None else int(end * SR)
        return to_wav(self.pcm[a:b])

    def mp3(self) -> bytes:
        """The whole cleaned call, compressed for engines that take the full recording."""
        return _ffmpeg(
            ["-f", "s16le", "-ar", str(SR), "-ac", "1", "-i", "pipe:0", "-c:a", "libmp3lame", "-b:a", "64k", "-f", "mp3", "pipe:1"],
            _to_s16(self.pcm),
        )


def available() -> bool:
    return shutil.which("ffmpeg") is not None


def prepare(audio: bytes) -> Prepared:
    """Decodes, cleans and chunks one recording."""
    started = time.monotonic()
    raw = decode(audio)
    if len(raw) < FRAME:
        raise PreprocessError("The recording is too short to contain speech.")
    clipped_pct = round(float(np.mean(np.abs(raw) > 0.99)) * 100, 3)
    filters = filter_chain(clipped_pct)
    cleaned = clean(raw, filters)
    gain_db = level_gain(cleaned)
    cleaned = apply_gain(cleaned, gain_db)
    probs = speech_probs(cleaned)
    regions = speech_regions(probs)
    chunks = make_chunks(regions, probs, len(cleaned) / SR)
    speech = np.repeat(probs >= SPEECH_ON, FRAME)[: len(cleaned)]
    before, after = level_stats(raw, speech), level_stats(cleaned, speech)
    duration = len(cleaned) / SR
    speech_sec = sum(e - s for s, e in regions) * FRAME_S
    return Prepared(
        pcm=cleaned,
        chunks=chunks,
        stats={
            "duration_sec": round(duration, 2),
            "speech_sec": round(speech_sec, 2),
            "speech_ratio": round(speech_sec / duration, 3) if duration else 0,
            "chunk_count": len(chunks),
            "longest_chunk_sec": round(max((c["end"] - c["start"] for c in chunks), default=0), 2),
            "clipped_pct": clipped_pct,
            "before": before,
            "after": after,
            "filters": filters,
            "gain_db": gain_db,
            "vad": "silero-vad 6 (onnx)",
            "ms": int((time.monotonic() - started) * 1000),
        },
    )


def clean_slice(audio: bytes, start: float, end: float, filters: str, gain_db: float = 0.0) -> bytes:
    """One chunk's cleaned audio as WAV, rebuilt from the original upload.

    Only the slice (plus a second either side, so the filters settle) is cleaned,
    which keeps this fast on long calls.
    """
    raw = decode(audio)
    a, b = max(0, int((start - 1) * SR)), min(len(raw), int((end + 1) * SR))
    cleaned = apply_gain(clean(raw[a:b], filters), gain_db)
    return to_wav(cleaned[int(start * SR) - a: int(end * SR) - a])


# ── decoding and cleaning ───────────────────────────────────────────────────

def decode(audio: bytes) -> np.ndarray:
    """Any accepted upload → float32 16 kHz mono (stereo channels are averaged)."""
    with tempfile.NamedTemporaryFile() as tmp:
        tmp.write(audio)
        tmp.flush()
        # Same lock-down as ffprobe in audio.py: only this file, only audio demuxers.
        out = _ffmpeg(["-protocol_whitelist", "file", "-format_whitelist", FFPROBE_FORMATS, "-i", tmp.name,
                       "-vn", "-ac", "1", "-ar", str(SR), "-f", "s16le", "pipe:1"])
    return np.frombuffer(out, dtype=np.int16).astype(np.float32) / 32768


AFFTDN_DELAY = 400  # samples at 16 kHz (25 ms): afftdn's FFT window delays its output by this much


def clean(pcm: np.ndarray, filters: str) -> np.ndarray:
    """Runs the filter chain; the result lines up sample for sample with the input."""
    delay = AFFTDN_DELAY if "afftdn" in filters else 0
    padded = np.pad(pcm, (0, delay)) if delay else pcm  # feed extra so the delayed tail comes out too
    out = _ffmpeg(["-f", "s16le", "-ar", str(SR), "-ac", "1", "-i", "pipe:0", "-af", filters, "-f", "s16le", "pipe:1"],
                  _to_s16(padded))
    cleaned = np.frombuffer(out, dtype=np.int16).astype(np.float32)[delay:] / 32768
    if len(cleaned) < len(pcm):
        cleaned = np.pad(cleaned, (0, len(pcm) - len(cleaned)))
    return cleaned[: len(pcm)]


def level_gain(pcm: np.ndarray) -> float:
    """Gain (dB) that puts the loud frames at TARGET_DB without pushing any peak past 0.98."""
    n = len(pcm) // FRAME
    if not n:
        return 0.0
    rms = np.sqrt(np.mean(pcm[: n * FRAME].reshape(n, FRAME) ** 2, axis=1))
    loud = float(np.percentile(rms, 95))
    peak = float(np.max(np.abs(pcm)))
    if loud < 1e-5 or peak < 1e-5:  # silence: nothing to bring up
        return 0.0
    gain = min(TARGET_DB - 20 * np.log10(loud), 20 * np.log10(0.98 / peak), MAX_GAIN_DB)
    return round(float(gain), 2)


def apply_gain(pcm: np.ndarray, gain_db: float) -> np.ndarray:
    return pcm if not gain_db else np.clip(pcm * np.float32(10 ** (gain_db / 20)), -1, 1)


def _ffmpeg(args: list[str], stdin: bytes | None = None) -> bytes:
    if not available():
        raise PreprocessError("ffmpeg is not installed.")
    try:
        p = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", *args], input=stdin, capture_output=True, timeout=600, check=False)
    except subprocess.TimeoutExpired:
        raise PreprocessError("Audio processing timed out.")
    if p.returncode != 0:
        detail = " ".join(p.stderr.decode(errors="replace").split())[-200:]
        raise PreprocessError(f"Could not decode the audio: {detail or 'ffmpeg failed'}")
    return p.stdout


def _to_s16(pcm: np.ndarray) -> bytes:
    return (np.clip(pcm, -1, 1) * 32767).astype("<i2").tobytes()


def to_wav(pcm: np.ndarray) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(_to_s16(pcm))
    return buf.getvalue()


# ── voice activity ──────────────────────────────────────────────────────────

_session = None
_session_lock = threading.Lock()


def _vad():
    global _session
    with _session_lock:
        if _session is None:
            import onnxruntime

            opts = onnxruntime.SessionOptions()
            opts.inter_op_num_threads = 1
            opts.intra_op_num_threads = 1
            _session = onnxruntime.InferenceSession(str(MODEL_PATH), sess_options=opts, providers=["CPUExecutionProvider"])
    return _session


def speech_probs(pcm: np.ndarray) -> np.ndarray:
    """Probability of speech for every 32 ms frame (Silero VAD, run like its own OnnxWrapper)."""
    session = _vad()
    n = -(-len(pcm) // FRAME)
    x = np.pad(pcm, (0, n * FRAME - len(pcm))).astype(np.float32)
    state = np.zeros((2, 1, 128), dtype=np.float32)
    context = np.zeros((1, 64), dtype=np.float32)
    sr = np.array(SR, dtype=np.int64)
    probs = np.empty(n, dtype=np.float32)
    for i in range(n):
        inp = np.concatenate([context, x[None, i * FRAME:(i + 1) * FRAME]], axis=1)
        out, state = session.run(None, {"input": inp, "state": state, "sr": sr})
        probs[i] = out[0][0]
        context = inp[:, -64:]
    return probs


def speech_regions(probs: np.ndarray) -> list[tuple[int, int]]:
    """Speech stretches as [start, end) frame indices, with breaths and tiny gaps smoothed out."""
    regions, start = [], None
    for i, p in enumerate(probs):
        if start is None and p >= SPEECH_ON:
            start = i
        elif start is not None and p < SPEECH_OFF:
            regions.append([start, i])
            start = None
    if start is not None:
        regions.append([start, len(probs)])
    merged: list[list[int]] = []
    for s, e in regions:
        if merged and (s - merged[-1][1]) * FRAME_S < MIN_SILENCE_S:
            merged[-1][1] = e
        else:
            merged.append([s, e])
    return [(s, e) for s, e in merged if (e - s) * FRAME_S >= MIN_SPEECH_S]


# ── chunking ────────────────────────────────────────────────────────────────

def make_chunks(regions: list[tuple[int, int]], probs: np.ndarray, duration: float,
                max_s: float = MAX_CHUNK_S) -> list[dict]:
    if not regions:
        return []
    max_f = int((max_s - 2 * PAD_S) / FRAME_S)   # room for the padding on both sides
    min_f = int(MIN_CHUNK_S / FRAME_S)
    hard_f = int(HARD_GAP_S / FRAME_S)

    pieces = []
    for s, e in regions:
        pieces.extend(_split_long(s, e, probs, max_f, min_f))

    groups = [[pieces[0]]]
    for p in pieces[1:]:
        if p[0] - groups[-1][-1][1] >= hard_f:
            groups.append([p])
        else:
            groups[-1].append(p)

    spans = []
    for g in groups:
        spans.extend(_split_group(g, max_f, min_f))

    chunks = []
    for i, g in enumerate(spans):
        s, e = g[0][0] * FRAME_S, g[-1][1] * FRAME_S
        prev_end = spans[i - 1][-1][1] * FRAME_S if i else 0.0
        next_start = spans[i + 1][0][0] * FRAME_S if i + 1 < len(spans) else duration
        start = max(0.0, s - min(PAD_S, (s - prev_end) / 2 if i else PAD_S))
        end = min(duration, e + min(PAD_S, (next_start - e) / 2 if i + 1 < len(spans) else PAD_S))
        chunks.append({
            "idx": i,
            "start": round(start, 2),
            "end": round(end, 2),
            "speech_sec": round(sum(pe - ps for ps, pe in g) * FRAME_S, 2),
        })
    return chunks


def _split_long(s: int, e: int, probs: np.ndarray, max_f: int, min_f: int) -> list[tuple[int, int]]:
    """Someone talked longer than a chunk without pausing: cut at the least speech-like moment."""
    out = []
    smooth = np.convolve(probs, np.ones(5) / 5, mode="same")
    while e - s > max_f:
        lo, hi = s + min(max_f // 2, max(min_f, max_f - min_f)), s + max_f
        cut = lo + int(np.argmin(smooth[lo:hi]))
        out.append((s, cut))
        s = cut
    out.append((s, e))
    return out


def _split_group(g: list[tuple[int, int]], max_f: int, min_f: int) -> list[list[tuple[int, int]]]:
    """Splits at the longest pause until every span fits, avoiding stubs shorter than MIN_CHUNK_S."""
    if len(g) == 1 or g[-1][1] - g[0][0] <= max_f:
        return [g]
    cuts = range(len(g) - 1)                       # cut between g[i] and g[i+1]
    ok = [i for i in cuts if g[i][1] - g[0][0] >= min_f and g[-1][1] - g[i + 1][0] >= min_f]
    best = max(ok or cuts, key=lambda i: g[i + 1][0] - g[i][1])
    return _split_group(g[: best + 1], max_f, min_f) + _split_group(g[best + 1:], max_f, min_f)


# ── measurements ────────────────────────────────────────────────────────────

def level_stats(pcm: np.ndarray, speech: np.ndarray) -> dict:
    """Median level of speech and of the pauses, in dBFS, and the gap between them (an SNR estimate)."""
    n = len(pcm) // FRAME
    frames = pcm[: n * FRAME].reshape(n, FRAME)
    rms_db = np.maximum(20 * np.log10(np.sqrt(np.mean(frames ** 2, axis=1)) + 1e-9), -90)  # digital silence
    is_speech = speech[: n * FRAME].reshape(n, FRAME).mean(axis=1) > 0.5
    speech_db = float(np.median(rms_db[is_speech])) if is_speech.any() else None
    noise_db = float(np.median(rms_db[~is_speech])) if (~is_speech).any() else None
    snr = speech_db - noise_db if speech_db is not None and noise_db is not None else None
    r = lambda v: round(v, 1) if v is not None else None  # noqa: E731
    return {"speech_db": r(speech_db), "noise_db": r(noise_db), "snr_db": r(snr)}
