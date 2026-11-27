"""The trained-model (http) engine sends the whole recording and keeps the model's answer."""

import httpx

from app.services import stt


def test_the_whole_file_is_sent(monkeypatch):
    sent = []

    def post(url, files, timeout):
        sent.append(files["file"])
        body = {"text": "salam", "segments": [{"start": 0.1, "end": 1.0, "text": "salam"}], "confidence": 0.9, "model": "darija-ft-v1"}
        return httpx.Response(200, json=body, request=httpx.Request("POST", url))

    monkeypatch.setattr(stt.httpx, "post", post)
    out = stt.HttpSTT().transcribe(b"whole", "call.mp3", "audio/mpeg", 50)
    assert [(name, len(audio)) for name, audio, _ in sent] == [("call.mp3", 5)]
    assert out["engine"] == "darija-ft-v1" and out["segments"][0]["speaker"] == "unknown"


def test_text_without_segments_is_split_on_the_timeline(monkeypatch):
    monkeypatch.setattr(stt.httpx, "post", lambda url, files, timeout: httpx.Response(
        200, json={"text": "Première phrase. Deuxième phrase."}, request=httpx.Request("POST", url)))
    out = stt.HttpSTT().transcribe(b"x", "call.mp3", "audio/mpeg", 10)
    assert out["segments"] and all(s["end"] <= 10.01 for s in out["segments"])
