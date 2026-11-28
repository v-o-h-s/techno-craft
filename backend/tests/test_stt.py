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



def test_native_translation_keeps_original_text_and_segment_alignment(monkeypatch):
    body = {
        "transcript": "Bonjour. Au revoir.",
        "duration_seconds": 8,
        "translation": "Hello. Goodbye.",
        "translation_language": "en",
        "translation_status": "translated",
        "segments": [
            {"text": "Bonjour.", "translation_en": "Hello.", "timing": "estimated", "start": None, "end": None},
            {"text": "Au revoir.", "translation_en": "Goodbye.", "timing": "estimated", "start": None, "end": None},
        ],
    }
    monkeypatch.setattr(stt.httpx, "post", lambda url, **_: httpx.Response(
        200, json=body, request=httpx.Request("POST", url)))
    result = stt.HttpSTT().transcribe(b"x", "call.mp3", "audio/mpeg", None)
    assert result["native_asr"] and result["text"] == body["transcript"]
    assert result["translation"] == body["translation"]
    assert result["segments"][0]["translation_en"] == "Hello."
    assert result["segments"][-1]["end"] == 8
    assert all(s["timing"] == "estimated" for s in result["segments"])


def test_native_translation_can_be_disabled_without_changing_asr_options(monkeypatch):
    monkeypatch.setattr(stt.model_gateway, "active", lambda _: stt.model_gateway.Preset(
        language="fr", chunk_seconds=8, asr_translate=False))

    def post(url, **_):
        assert dict(httpx.URL(url).params) == {
            "language": "fr", "punctuation": "true", "chunk_seconds": "8",
            "channel_roles": "none", "translate": "false",
        }
        return httpx.Response(200, json={"transcript": "Bonjour.", "translation_status": "disabled"},
                              request=httpx.Request("POST", url))

    monkeypatch.setattr(stt.httpx, "post", post)
    result = stt.HttpSTT().transcribe(b"x", "call.mp3", "audio/mpeg", None)
    assert result["native_asr"] and result["translation"] is None
    assert result["text"] == "Bonjour."
