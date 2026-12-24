from __future__ import annotations

import base64
import json
import threading

import httpx
import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from support.scripted_call import Plain

from aidovox.app import create_app
from aidovox.config import Settings
from aidovox.voice.adapters import OpenAICompatibleAdapter
from aidovox.voice.contracts import ComponentProfileView, VoiceError

ORIGIN = {"origin": "http://testserver"}
MODEL = {
    "source_kind": "local_endpoint",
    "via_browser": True,
    "adapter": "openai_compatible",
    "model_id": "synthetic",
    "base_url": "http://127.0.0.1:11434/v1",
}


@pytest.fixture
def client(tmp_path):
    settings = Settings(
        data_dir=tmp_path, secret_dir=tmp_path / "secrets", artifact_dir=tmp_path / "artifacts"
    )
    app = create_app(settings)
    login = {"username": "synthetic-admin", "password": "synthetic-admin-password"}
    with TestClient(app, client=("127.0.0.1", 9000)) as client:
        token = app.state.auth.bootstrap_path.read_text()
        client.post("/auth/bootstrap", json={**login, "setup_token": token})
        client.headers["X-CSRF-Token"] = client.post("/auth/login", json=login).json()["csrf_token"]
        yield client


class Tab:
    """A page that answers like a model server on the operator's computer."""

    def __init__(self, socket, answers):
        self.socket, self.answers, self.seen, self.cancelled = socket, answers, [], []
        assert socket.receive_json() == {"ready": True}
        self.thread = threading.Thread(target=self.work, daemon=True)
        self.thread.start()

    def work(self):
        while True:
            try:
                message = self.socket.receive_json()
            except Exception:  # noqa: BLE001 - the test closed the socket
                return
            if message.get("cancel"):
                self.cancelled.append(message["id"])
                continue
            self.seen.append(message)
            answer = self.answers(message)
            if answer is None:
                self.socket.send_json({"id": message["id"], "error": True})
                continue
            status, kind, pieces = answer
            self.socket.send_json({"id": message["id"], "status": status, "type": kind})
            for piece in pieces:
                self.socket.send_bytes(message["id"].to_bytes(4, "big") + piece)
            self.socket.send_json({"id": message["id"], "end": True})


def ollama(message):
    if message["path"].endswith("/models"):
        return 200, "application/json", [b'{"data": [{"id": ', b'"synthetic:latest"}]}']
    line = b'data: {"choices": [{"delta": {"content": "%s"}, "finish_reason": %s}]}\n\n'
    return 200, "text/event-stream", [line % (b"Good ", b"null"), line % (b"day", b'"stop"')]


HI = [{"role": "user", "content": "Hi"}]


async def listen(voice, owner):
    return [piece async for piece in voice.chat_stream(owner, HI)]


def account(client):
    return client.get("/auth/me").json()["account"]["id"]


def save(client, component="llm", **change):
    return client.put(f"/api/voice/profiles/{component}", json={**MODEL, **change})


def test_a_model_behind_the_tab_is_checked_used_and_missed_when_the_tab_closes(client):
    voice, owner = client.app.state.voice, account(client)
    assert save(client).json()["via_browser"] is True
    check = "/api/voice/profiles/llm/test"
    assert client.post(check, json={}).json()["health"]["code"] == "browser"

    with client.websocket_connect("/api/bridge", headers=ORIGIN) as socket:
        tab = Tab(socket, ollama)
        # No key is needed, and the check does not block the loop that brings the answer.
        assert client.post(check, json={}).json()["health"]["ok"] is True
        assert client.post("/api/voice/profiles/llm/activate", json={}).status_code == 200
        assert client.portal.call(listen, voice, owner) == ["Good ", "day"]
        sent = tab.seen[-1]
        place = [sent[name] for name in ("method", "host", "port", "path", "query")]
        assert place == ["POST", "127.0.0.1", 11434, "/v1/chat/completions", ""]
        assert json.loads(base64.b64decode(sent["body"]))["model"] == "synthetic"
        assert not {"host", "user-agent", "content-length"} & set(sent["headers"])
        state = {c["component"]: c["state"] for c in readiness(client)["components"]}
        assert (state["llm"], state["dialogue"]) == ("active", "ready")

    tab.thread.join(3)
    with pytest.raises(VoiceError, match="llm_failed"):
        client.portal.call(voice.chat, owner, HI)
    report = readiness(client)
    state = {c["component"]: c["state"] for c in report["components"]}
    assert (state["llm"], state["dialogue"]) == ("browser_offline", "browser_offline")
    assert report["can_call"] is False


def readiness(client):
    return client.get("/api/readiness").json()


def test_a_tab_that_closes_while_the_line_is_checked_is_already_offline(client, monkeypatch):
    save(client)
    service = client.app.state.readiness
    with client.websocket_connect("/api/bridge", headers=ORIGIN) as socket:
        tab = Tab(socket, ollama)
        client.post("/api/voice/profiles/llm/test", json={})
        client.post("/api/voice/profiles/llm/activate", json={})
    tab.thread.join(3)
    closed = []
    monkeypatch.setattr(service.voice, "browser_offline", lambda *_: bool(closed))

    async def line(_account_id):
        closed.append(True)
        return "ready"

    monkeypatch.setattr(service, "_telephony", line)
    report = readiness(client)
    state = {c["component"]: c["state"] for c in report["components"]}
    assert (state["telephony"], state["llm"]) == ("ready", "browser_offline")
    assert report["can_call"] is False


def test_a_page_that_cannot_reach_the_model_is_a_failed_connection(client):
    save(client)
    with client.websocket_connect("/api/bridge", headers=ORIGIN) as socket:
        Tab(socket, lambda _message: None)
        health = client.post("/api/voice/profiles/llm/test", json={}).json()["health"]
    assert health["code"] == "connect"


def test_closing_the_tab_ends_a_running_reply_at_once(client):
    voice, owner = client.app.state.voice, account(client)
    save(client)
    with client.app.state.database.transaction() as connection:
        connection.execute("UPDATE voice_component_profiles SET state = 'active', active = 1")
    failed = []

    def talk():
        try:
            client.portal.call(voice.chat, owner, HI)
        except VoiceError as error:
            failed.append(error.code)

    with client.websocket_connect("/api/bridge", headers=ORIGIN) as socket:
        assert socket.receive_json() == {"ready": True}
        caller = threading.Thread(target=talk)
        caller.start()
        assert socket.receive_json()["method"] == "POST"
    caller.join(3)
    assert failed == ["llm_failed"]


def test_a_reply_nobody_waits_for_is_stopped_in_the_tab(client):
    save(client)
    with client.websocket_connect("/api/bridge", headers=ORIGIN) as socket:
        assert socket.receive_json() == {"ready": True}
        transport = client.app.state.bridge.transport(account(client))
        answers = []

        async def ask():
            async with (
                httpx.AsyncClient(transport=transport, timeout=5) as http,
                http.stream("GET", "http://127.0.0.1:1/x") as response,
            ):
                answers.append(await anext(response.aiter_raw()))

        caller = threading.Thread(target=client.portal.call, args=(ask,))
        caller.start()
        number = socket.receive_json()["id"]
        socket.send_json({"id": number, "status": 200, "type": "text/plain"})
        socket.send_bytes(number.to_bytes(4, "big") + b"first")
        assert socket.receive_json() == {"id": number, "cancel": True}
        caller.join(3)
        assert answers == [b"first"]


def test_the_page_that_comes_back_replaces_its_dead_connection(client):
    voice, owner = client.app.state.voice, account(client)
    save(client)
    with client.app.state.database.transaction() as connection:
        connection.execute("UPDATE voice_component_profiles SET state = 'active', active = 1")
    heard = []

    def talk():
        heard.extend(client.portal.call(listen, voice.for_calls(), owner))

    with client.websocket_connect("/api/bridge", headers=ORIGIN) as dead:
        assert dead.receive_json() == {"ready": True}
        caller = threading.Thread(target=talk)
        caller.start()
        assert dead.receive_json()["method"] == "POST"  # and the network is gone
        with client.websocket_connect("/api/bridge", headers=ORIGIN) as back:
            tab = Tab(back, ollama)
            caller.join(5)
            # The same turn goes on through the new connection.
            assert (heard, len(tab.seen)) == (["Good ", "day"], 1)
            assert client.app.state.bridge.connected(owner)


def test_a_model_cannot_be_turned_on_or_off_while_it_is_checked(client):
    save(client)
    client.app.state.setting_up = True
    for path in ("llm/activate", "decision/deactivate", "llm/test"):
        reply = client.post(f"/api/voice/profiles/{path}", json={})
        assert (reply.status_code, reply.json()["detail"]["code"]) == (409, "model_check_running")
    client.app.state.setting_up = False


def test_only_one_signed_in_computer_is_the_bridge(client):
    with client.websocket_connect("/api/bridge", headers=ORIGIN) as first:
        assert first.receive_json() == {"ready": True}
        login = {"username": "synthetic-admin", "password": "synthetic-admin-password"}
        client.post("/auth/login", json=login)  # another session
        with client.websocket_connect("/api/bridge", headers=ORIGIN) as second:
            with pytest.raises(WebSocketDisconnect) as closed:
                second.receive_json()
            assert closed.value.code == 4009
        with (
            pytest.raises(WebSocketDisconnect),
            client.websocket_connect("/api/bridge", headers={"origin": "http://evil.example"}),
        ):
            pass
    client.cookies.clear()
    with (
        pytest.raises(WebSocketDisconnect),
        client.websocket_connect("/api/bridge", headers=ORIGIN),
    ):
        pass


@pytest.mark.parametrize(
    "change",
    [
        {"base_url": "http://192.0.2.7:11434/v1"},
        {"base_url": "https://127.0.0.1:11434/v1"},
        {"base_url": "http://127.0.0.2:11434/v1"},
        {"source_kind": "external_endpoint", "token": "synthetic"},
    ],
)
def test_the_tab_only_leads_to_its_own_computer(client, change):
    assert save(client, **change).status_code == 422


def test_a_cloud_key_does_not_follow_the_model_to_this_computer(client):
    cloud = {
        **MODEL,
        "source_kind": "external_endpoint",
        "via_browser": False,
        "base_url": "https://openrouter.ai/api/v1",
        "token": "synthetic-key",
    }
    assert save(client, **cloud).json()["credential_configured"] is True
    assert save(client).json()["credential_configured"] is False


@pytest.mark.parametrize("host", ["127.0.0.1:9000", "openrouter.ai"])
def test_speech_is_uploaded_as_a_file_except_to_openrouter(host):
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json={"text": "Hello"})

    profile = ComponentProfileView(
        component="stt",
        source_kind="local_endpoint",
        adapter="openai_compatible",
        model_id="whisper",
        base_url=f"http://{host}/v1",
    )
    model = OpenAICompatibleAdapter("stt", profile, None, httpx.MockTransport(handler))
    adapter = Plain(model)
    assert adapter.transcribe(b"RIFF-sound", language="es") == "Hello"
    request = seen[0]
    if host == "openrouter.ai":
        assert base64.b64decode(json.loads(request.content)["input_audio"]["data"]) == b"RIFF-sound"
        return
    assert request.headers["content-type"].startswith("multipart/form-data")
    for part in (b'filename="speech.wav"', b"RIFF-sound", b'name="language"\r\n\r\nes'):
        assert part in request.content


def test_a_speech_server_without_a_list_of_models_passes_the_check():
    def handler(request):
        if request.url.path.endswith("/models"):
            return httpx.Response(404)
        return httpx.Response(200, json={"text": ""})

    profile = ComponentProfileView(
        component="stt",
        source_kind="local_endpoint",
        adapter="openai_compatible",
        model_id="whisper",
        base_url="http://127.0.0.1:9000/v1",
    )
    adapter = OpenAICompatibleAdapter("stt", profile, None, httpx.MockTransport(handler))
    probe = Plain(adapter).probe()
    assert probe.health.ok


@pytest.mark.parametrize("host", ["host.docker.internal", "192.168.1.5", "llm.example.com"])
def test_only_a_server_outside_the_local_network_needs_a_key(client, host):
    change = {"source_kind": "external_endpoint", "via_browser": False}
    saved = save(client, base_url=f"http://{host}:11434/v1", **change)
    assert saved.status_code == (422 if host == "llm.example.com" else 200)
