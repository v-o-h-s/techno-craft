"""The fine-tuned (http) engine transcribes chunk by chunk and puts results back on the call's timeline."""

import httpx
import pytest

from app.services import stt


class FakeASR:
    """Answers like the fine-tuned model would: times relative to the chunk it got."""

    def __init__(self, fail_on: str | None = None):
        self.files, self.fail_on = [], fail_on

    def __call__(self, url, files, timeout):
        name, audio, mime = files["file"]
        self.files.append((name, mime, len(audio)))
        if name == self.fail_on:
            raise httpx.ConnectError("down")
        n = int(name.split("-")[1].split(".")[0])
        body = {"text": f"text {n}", "segments": [{"start": 0.1, "end": 1.0, "text": f"text {n}"}],
                "confidence": 0.9 if n == 0 else 0.5, "model": "darija-ft-v1"}
        return httpx.Response(200, json=body, request=httpx.Request("POST", url))


CHUNKS = [
    {"idx": 0, "start": 0.0, "end": 10.0, "audio": b"a" * 10},
    {"idx": 1, "start": 12.5, "end": 15.0, "audio": b"b" * 10},
    {"idx": 2, "start": 20.0, "end": 50.0, "audio": b"c" * 10},
]


def test_chunks_are_sent_one_by_one(monkeypatch):
    fake = FakeASR()
    monkeypatch.setattr(stt.httpx, "post", fake)
    out = stt.HttpSTT().transcribe(b"whole", "call.mp3", "audio/mpeg", 50, chunks=CHUNKS)
    assert sorted(f[0] for f in fake.files) == ["chunk-0000.wav", "chunk-0001.wav", "chunk-0002.wav"]
    assert all(f[1] == "audio/wav" for f in fake.files)
    assert out["chunk_texts"] == ["text 0", "text 1", "text 2"]
    assert [(s["start"], s["end"]) for s in out["segments"]] == [(0.1, 1.0), (12.6, 13.5), (20.1, 21.0)]
    assert out["engine"] == "darija-ft-v1"
    # weighted by chunk length: (0.9·10 + 0.5·2.5 + 0.5·30) / 42.5
    assert out["confidence"] == pytest.approx(0.594, abs=1e-3)


def test_a_failing_chunk_fails_the_call(monkeypatch):
    monkeypatch.setattr(stt.httpx, "post", FakeASR(fail_on="chunk-0001.wav"))
    with pytest.raises(stt.STTError):
        stt.HttpSTT().transcribe(b"whole", "call.mp3", "audio/mpeg", 50, chunks=CHUNKS)


def test_without_chunks_the_whole_file_is_sent(monkeypatch):
    fake = FakeASR()
    monkeypatch.setattr(stt.httpx, "post", lambda url, files, timeout: fake(url, {"file": ("chunk-0000.wav", *files["file"][1:])}, timeout))
    out = stt.HttpSTT().transcribe(b"whole", "call.mp3", "audio/mpeg", 50)
    assert len(fake.files) == 1 and out["chunk_texts"] is None


def test_engines_that_hear_the_whole_call_ignore_chunks():
    assert stt.HttpSTT.uses_chunks and not stt.OpenRouterSTT.uses_chunks and not stt.MockSTT.uses_chunks
