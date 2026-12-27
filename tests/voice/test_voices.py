from __future__ import annotations

import base64

import httpx
import pytest
from support.scripted_call import Plain
from test_voice import save, voice  # noqa: F401 - the fixture

from aidovox.calls.prompts import DEFAULTS, shipped
from aidovox.calls.voice_runtime import VoiceCallRuntime
from aidovox.voice import service as voice_service
from aidovox.voice.adapters import build_adapter
from aidovox.voice.voices import CATALOG, voice_gender

GEMINI = "google/gemini-3.8-flash-lite-tts"
CLOUD = {
    "source_kind": "external_endpoint",
    "adapter": "openai_compatible",
    "base_url": "https://speech.example.invalid/v1",
    "token": "synthetic-secret",
}


def test_listed_voices_have_one_gender_and_others_none():
    for voices in CATALOG.values():
        names = [name for group in voices.values() for name in group]
        assert len(names) == len(set(names))
    assert voice_gender(GEMINI, "Kore") == "female"
    assert voice_gender("elevenlabs/eleven-flash-v2.5", "george") == "male"
    assert voice_gender("elevenlabs/eleven-flash-v2.5", "river") is None
    assert voice_gender(GEMINI, "george") is None
    assert voice_gender("own-model", "Kore") is None and voice_gender(None, None) is None


@pytest.mark.parametrize(("name", "form"), [("Kore", "я поняла"), ("Charon", "я понял»")])
def test_the_assistant_speaks_of_itself_in_the_gender_of_its_voice(voice, name, form):  # noqa: F811
    app, client, account, _ = voice
    assert save(client, "tts", **CLOUD, model_id=GEMINI, voice=name).status_code == 200
    runtime = VoiceCallRuntime(app.state.voice, account)
    runtime.prompts = shipped("ru")
    assert form in runtime._instructions("Russian")
    assert form not in runtime._instructions("English")
    task = client.post("/api/simulation-demo").json()["document"]
    task["conversation"]["language"]["primary_locale"] = "es-ES"
    prompt = client.post("/api/calls/runtime/prompt-preview", json=task).json()["prompt"]
    assert ("feminine" in prompt) == (name == "Kore") and ("masculine" in prompt) != (
        name == "Kore"
    )


def test_an_unknown_voice_adds_no_instruction():
    assert "forms when you speak" not in DEFAULTS.compose("System.", "Russian")


def test_a_sample_speaks_in_the_chosen_voice_without_changing_the_saved_one(voice, monkeypatch):  # noqa: F811
    app, client, account, _ = voice
    body = {"model_id": GEMINI, "voice": "Kore", "language": "ru"}
    path = "/api/voice/voices/sample"
    assert client.post(path, json=body).json()["detail"]["code"] == "tts_not_active"
    saved = {**CLOUD, "model_id": GEMINI, "voice": "Charon"}
    assert save(client, "tts", **saved).status_code == 200
    asked = []

    def answer(request):
        asked.append(request)
        return httpx.Response(200, content=b"\x01\x00" * 240)

    monkeypatch.setattr(
        voice_service,
        "build_adapter",
        lambda component, view, token, _: build_adapter(
            component, view, token, httpx.MockTransport(answer)
        ),
    )
    reply = client.post(path, json=body)
    assert base64.b64decode(reply.json()["audio_base64"]).startswith(b"RIFF")
    sent = httpx.Response(200, content=asked[0].content).json()
    assert (sent["voice"], sent["input"]) == ("Kore", DEFAULTS.greeting("ru"))
    assert asked[0].headers["authorization"] == "Bearer synthetic-secret"
    assert Plain(app.state.voice).gender(account) == "male"
    client.headers.pop("X-CSRF-Token")
    assert client.post(path, json=body).status_code == 403
    client.cookies.clear()
    assert client.get("/api/voice/voices").status_code == 401
