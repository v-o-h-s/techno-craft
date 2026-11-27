"""Cleaning + silence chunking. Uses the simulator's sample calls as real speech."""

import subprocess
from pathlib import Path

import numpy as np
import pytest

from app.services import preprocess as p

SAMPLES = sorted((Path(__file__).resolve().parents[2] / "simulator" / "samples").glob("*.mp3"))
SR = p.SR
rng = np.random.default_rng(0)

pytestmark = pytest.mark.skipif(not p.available() or not SAMPLES, reason="needs ffmpeg and the simulator samples")


@pytest.fixture(scope="module")
def speech() -> list[np.ndarray]:
    return [p.decode(f.read_bytes()) for f in SAMPLES]


def silence(s: float) -> np.ndarray:
    return np.zeros(int(s * SR), np.float32)


def build(*parts) -> bytes:
    return p.to_wav(np.concatenate(parts).astype(np.float32))


def assert_valid(chunks: list[dict], duration: float, max_s: float = p.MAX_CHUNK_S):
    assert [c["idx"] for c in chunks] == list(range(len(chunks)))
    for c in chunks:
        assert 0 <= c["start"] < c["end"] <= duration + 1e-6
        assert c["end"] - c["start"] <= max_s + 1e-6
        assert 0 < c["speech_sec"] <= c["end"] - c["start"] + 1e-6
    for a, b in zip(chunks, chunks[1:]):
        assert a["end"] <= b["start"] + 1e-6, "chunks overlap"


def speech_covered(r: p.Prepared) -> float:
    """Share of the frames the VAD calls speech that fall inside some chunk."""
    probs = p.speech_probs(r.pcm)
    speech = np.zeros(len(probs), bool)
    for s, e in p.speech_regions(probs):
        speech[s:e] = True
    inside = np.zeros(len(probs), bool)
    for c in r.chunks:
        inside[int(c["start"] / p.FRAME_S): int(np.ceil(c["end"] / p.FRAME_S))] = True
    return (speech & inside).sum() / max(speech.sum(), 1)


# ── real recordings ─────────────────────────────────────────────────────────

@pytest.mark.parametrize("path", SAMPLES, ids=lambda f: f.stem)
def test_sample_calls(path):
    r = p.prepare(path.read_bytes())
    assert r.chunks, "speech was missed"
    assert_valid(r.chunks, r.stats["duration_sec"])
    assert 0.5 < r.stats["speech_ratio"] <= 1
    assert r.stats["after"]["speech_db"] > -30, "speech should be brought to a usable level"


def test_timeline_is_preserved(speech):
    x = np.concatenate([silence(1), speech[0], silence(1)])
    assert len(p.clean(x, p.filter_chain(0))) == len(x)
    r, alone = p.prepare(p.to_wav(x)), p.prepare(p.to_wav(speech[0]))
    assert len(r.pcm) == len(x)
    # 1 s of silence in front moves the chunks by 1 s (give or take the VAD's few-frame jitter).
    assert abs(r.chunks[0]["start"] - alone.chunks[0]["start"] - 1) <= p.PAD_S
    # And the cleaned signal is not delayed against the original: best alignment is at lag 0.
    a, b = x[SR: 9 * SR], r.pcm[SR: 9 * SR]
    lags = range(-160, 161)
    best = max(lags, key=lambda k: float(np.dot(a[160:-160], np.roll(b, -k)[160:-160])))
    assert abs(best) <= 2, f"cleaning shifted the audio by {best} samples"


# ── chunking ────────────────────────────────────────────────────────────────

def test_short_pause_stays_in_one_chunk(speech):
    a, b = speech[1], speech[2]  # 7 s + 8 s
    r = p.prepare(build(silence(0.5), a, silence(0.8), b, silence(0.5)))
    assert len(r.chunks) == 1


def test_long_pause_always_splits(speech):
    a, b = speech[1], speech[2]
    r = p.prepare(build(silence(0.5), a, silence(3.0), b, silence(0.5)))
    assert len(r.chunks) == 2
    cut = (r.chunks[0]["end"] + r.chunks[1]["start"]) / 2
    assert len(a) / SR + 0.5 < cut < len(a) / SR + 3.5, "the cut must land inside the pause"


def test_long_call_is_cut_at_pauses(speech):
    parts, pauses = [silence(1)], []
    t = 1.0
    for i in range(12):
        s = speech[i % len(speech)]
        parts.append(s)
        t += len(s) / SR
        gap = [0.6, 1.2, 0.4, 2.5][i % 4]
        pauses.append((t, t + gap))
        parts.append(silence(gap))
        t += gap
    r = p.prepare(build(*parts))
    assert_valid(r.chunks, r.stats["duration_sec"])
    assert r.stats["duration_sec"] > 150
    assert speech_covered(r) >= 0.99
    for a, b in zip(r.chunks, r.chunks[1:]):
        cut = (a["end"] + b["start"]) / 2
        assert any(s - 0.3 <= cut <= e + 0.3 for s, e in pauses), f"cut at {cut:.2f}s is not in a pause"


def test_monologue_without_pauses_is_split(speech):
    glued = np.concatenate([np.concatenate([s, silence(0.04)]) for s in speech * 2])  # ~140 s, no real pause
    r = p.prepare(build(silence(0.5), glued, silence(0.5)))
    assert_valid(r.chunks, r.stats["duration_sec"])
    assert len(r.chunks) >= 5
    assert speech_covered(r) >= 0.99, "no speech may be dropped when cutting mid-speech"


@pytest.mark.parametrize("max_s", [15.0, 30.0, 60.0])
def test_max_length_is_respected(speech, max_s):
    x = np.concatenate([np.concatenate([s, silence(0.5)]) for s in speech * 3])
    probs = p.speech_probs(x)
    chunks = p.make_chunks(p.speech_regions(probs), probs, len(x) / SR, max_s=max_s)
    assert_valid(chunks, len(x) / SR, max_s)


def test_make_chunks_unit():
    """Algorithm only (no model): speech every 5 s, short pauses, one 3 s pause at 50 s."""
    f = lambda s: int(s / p.FRAME_S)  # noqa: E731
    regions = [(f(t), f(t + 4.5)) for t in np.arange(0, 50, 5)] + [(f(t), f(t + 4.5)) for t in np.arange(52.5, 95, 5)]
    probs = np.zeros(f(100), np.float32)
    for s, e in regions:
        probs[s:e] = 0.9
    chunks = p.make_chunks(regions, probs, 100.0)
    assert_valid(chunks, 100.0)
    assert any(abs(c["end"] - 49.5) < 0.3 for c in chunks), "the 3 s pause must end a chunk"
    assert min(c["end"] - c["start"] for c in chunks) >= p.MIN_CHUNK_S


def test_no_speech_gives_no_chunks():
    for x in (silence(20), (rng.standard_normal(20 * SR) * 0.02).astype(np.float32)):
        r = p.prepare(p.to_wav(x))
        assert r.chunks == [] and r.stats["speech_sec"] < 0.5


# ── cleaning ────────────────────────────────────────────────────────────────

def test_noise_is_reduced(speech):
    x = np.concatenate([silence(1), speech[1], silence(1)])
    noisy = x + rng.standard_normal(len(x)).astype(np.float32) * 0.01   # ~17 dB SNR line hiss
    r = p.prepare(p.to_wav(noisy))
    assert r.stats["after"]["snr_db"] > r.stats["before"]["snr_db"] + 1.5


def test_quiet_call_is_brought_up(speech):
    for s in speech:
        r = p.prepare(p.to_wav(np.concatenate([silence(1), s * 0.03, silence(1)])))   # 30 dB too quiet
        assert r.stats["after"]["speech_db"] > -32, s
        assert r.chunks


def test_loud_call_is_not_pushed_into_clipping(speech):
    r = p.prepare(p.to_wav(speech[1] / np.abs(speech[1]).max() * 0.97))
    assert np.abs(r.pcm).max() <= 0.99


def test_declip_only_when_clipped(speech):
    x = speech[0]
    clipped = np.clip(x / np.abs(x).max() * 4, -1, 1)
    assert "adeclip" in p.prepare(p.to_wav(clipped)).stats["filters"]
    assert "adeclip" not in p.prepare(p.to_wav(x)).stats["filters"]


# ── inputs ──────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("fmt", [
    ["-ar", "8000", "-c:a", "pcm_mulaw", "-f", "wav"],      # phone line
    ["-c:a", "libopus", "-b:a", "24k", "-f", "ogg"],       # WhatsApp-style voice note
    ["-c:a", "flac", "-f", "flac"],
    ["-c:a", "aac", "-f", "adts"],
    ["-ac", "2", "-f", "wav"],                              # stereo
], ids=["mulaw8k", "opus", "flac", "aac", "stereo"])
def test_formats(fmt):
    src = SAMPLES[0].read_bytes()
    out = subprocess.run(["ffmpeg", "-v", "error", "-i", "pipe:0", *fmt, "pipe:1"], input=src, capture_output=True, check=True).stdout
    ref, r = p.prepare(src), p.prepare(out)
    assert abs(r.stats["duration_sec"] - ref.stats["duration_sec"]) < 0.2
    assert abs(r.stats["speech_sec"] - ref.stats["speech_sec"]) < 1.5
    assert len(r.chunks) == len(ref.chunks)


def test_garbage_is_rejected():
    with pytest.raises(p.PreprocessError):
        p.prepare(b"definitely not audio" * 100)


def test_outputs(speech):
    r = p.prepare(SAMPLES[0].read_bytes())
    assert p.decode(r.mp3()).size > 0
    c = r.chunks[0]
    wav = r.wav(c["start"], c["end"])
    assert abs(len(p.decode(wav)) / SR - (c["end"] - c["start"])) < 0.05
    rebuilt = p.clean_slice(SAMPLES[0].read_bytes(), c["start"], c["end"], r.stats["filters"], r.stats["gain_db"])
    assert abs(len(rebuilt) - len(wav)) < 64
    a, b = p.decode(rebuilt), p.decode(wav)
    n = min(len(a), len(b))
    assert abs(20 * np.log10(np.std(a[:n]) / np.std(b[:n]))) < 1.5, "the rebuilt chunk should sound like the one the engine got"
