from __future__ import annotations

import asyncio
import json
import threading
import time
from array import array
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from support.scripted_call import CallRuntime, Voice, VoiceCallRuntime, collected, drive, until

from aidovox.app import create_app
from aidovox.calls.prompts import load_prompts
from aidovox.calls.voice_runtime import (
    RuntimeCoordinator,
    requested_language,
    transcript_language,
)
from aidovox.config import Settings
from aidovox.tasks.store import TaskNotFoundError
from aidovox.telephony.audiosocket import (
    TYPE_PCM_8K,
    TYPE_TERMINATE,
    TYPE_UUID,
    FrameBuffer,
    MediaSession,
    encode_frame,
)
from aidovox.telephony.runtime import AudioSocketServer
from aidovox.voice.contracts import VoiceError
from aidovox.voice.turn_log import recent_turns

CREDENTIALS = {"username": "synthetic-admin", "password": "synthetic-admin-password"}


@pytest.fixture
def calls(tmp_path):
    settings = Settings(
        data_dir=tmp_path, secret_dir=tmp_path / "secrets", artifact_dir=tmp_path / "artifacts"
    )
    app = create_app(settings)
    with TestClient(app, client=("127.0.0.1", 9000)) as client:
        setup_token = app.state.auth.bootstrap_path.read_text()
        assert (
            client.post(
                "/auth/bootstrap", json={**CREDENTIALS, "setup_token": setup_token}
            ).status_code
            == 201
        )
        login = client.post("/auth/login", json=CREDENTIALS).json()
        client.headers["X-CSRF-Token"] = login["csrf_token"]
        yield app, client


def make_runtime() -> CallRuntime:
    return CallRuntime(
        transcribe=lambda _: "x",
        reply=lambda _: "y",
        synthesize=lambda _: array("h", [1] * 800),
    )


def test_runtime_supervision_api(calls):
    app, client = calls
    runtime = make_runtime()
    app.state.runtime_registry.register("call-1", runtime)

    listing = client.get("/api/calls/runtime").json()
    assert [call["key"] for call in listing["calls"]] == ["call-1"]
    assert listing["calls"][0]["paused"] is False

    paused = client.post("/api/calls/runtime/call-1/control", json={"action": "pause"})
    assert paused.status_code == 200 and runtime.paused is True

    coached = client.post(
        "/api/calls/runtime/call-1/control", json={"action": "coach", "text": "be brief"}
    )
    assert coached.status_code == 200 and runtime.coach_notes == ["be brief"]

    empty = client.post(
        "/api/calls/runtime/call-1/control", json={"action": "coach", "text": "   "}
    )
    assert empty.status_code == 422

    missing = client.post("/api/calls/runtime/other/control", json={"action": "pause"})
    assert missing.status_code == 404

    keypad = "/api/calls/runtime/call-1/control"
    assert client.post(keypad, json={"action": "dtmf", "text": "1"}).status_code == 409
    sent: list[str] = []
    runtime.send_dtmf = sent.append
    assert client.post(keypad, json={"action": "dtmf", "text": "1x"}).status_code == 422
    assert client.post(keypad, json={"action": "dtmf", "text": "0#"}).status_code == 200
    assert sent == ["0#"] and client.get("/api/calls/runtime").json()["calls"][0]["keypad"]
    from aidovox.telephony.ami import DtmfError
    from aidovox.telephony.keypad import KeypadJob

    def rejected(keys: str) -> KeypadJob:
        future = asyncio.get_running_loop().create_future()
        future.set_exception(DtmfError(""))
        return KeypadJob(keys, future)

    runtime.send_dtmf = rejected
    failed = client.post(keypad, json={"action": "dtmf", "text": "5"})
    assert failed.status_code == 502 and failed.json()["detail"] == {
        "code": "dtmf_failed",
        "sent": "",
        "uncertain": "",
    }
    runtime.send_dtmf = sent.append

    assert client.post(keypad, json={"action": "translate", "text": "fr"}).status_code == 422
    assert client.post(keypad, json={"action": "translate", "text": "ru"}).status_code == 404
    runtime.translate = lambda text, _language: text.upper()
    assert client.post(keypad, json={"action": "translate", "text": "ru"}).status_code == 200
    assert client.get("/api/calls/runtime").json()["calls"][0]["translation"] == "ru"
    assert client.post(keypad, json={"action": "takeover", "text": "yes"}).status_code == 422
    # A takeover starts only on a live connection, which can always hand it back.
    refused = client.post(keypad, json={"action": "takeover", "text": "on"})
    assert refused.status_code == 409
    assert refused.json()["detail"]["code"] == "microphone_not_connected"
    assert runtime.takeover is False

    def until(check) -> None:
        for _ in range(500):  # up to five seconds on a slow runner
            if check():
                return
            time.sleep(0.01)
        pytest.fail("the live connection did not settle")

    origin = {"origin": "http://testserver"}
    live = "/api/calls/runtime/call-1/live"
    with client.websocket_connect(live, headers=origin) as socket:
        socket.send_text("takeover:on")
        assert socket.receive_text() == "takeover:on"  # the page waits for this
        assert runtime.takeover is True
        # Already taken over: the HTTP switch only confirms it.
        assert client.post(keypad, json={"action": "takeover", "text": "on"}).status_code == 200
        app.state.runtime_registry.get("call-1").broadcast(0, bytes(320))
        assert socket.receive_bytes() == bytes(321)
        socket.send_bytes(b"\x01\x00" * 160)
        for _ in range(100):
            if runtime.poll():
                break
            time.sleep(0.01)
        else:
            pytest.fail("microphone audio did not reach the call")
    # The operator's tab closed without handing back: the assistant gets the call again.
    until(lambda: not runtime.takeover)

    # The owner closes while another listener stays: the call is handed back.
    with client.websocket_connect(live, headers=origin) as listener:
        with client.websocket_connect(live, headers=origin) as operator:
            operator.send_text("takeover:on")
            assert operator.receive_text() == "takeover:on"
        until(lambda: not runtime.takeover)
        assert listener is not None
    # Another tab can neither take an active takeover nor be heard; the owner's close
    # still hands the call back while that tab stays open.
    with client.websocket_connect(live, headers=origin) as first:
        first.send_text("takeover:on")
        assert first.receive_text() == "takeover:on"
        with client.websocket_connect(live, headers=origin) as second:
            second.send_text("takeover:on")
            assert second.receive_text() == "takeover:busy"
            second.send_bytes(b"\x01\x00" * 160)
            time.sleep(0.1)
            assert runtime.poll() == []
            first.close()
            until(lambda: not runtime.takeover)
    # Hand-back over the same connection; another tab's takeover:off changes nothing.
    with (
        client.websocket_connect(live, headers=origin) as other,
        client.websocket_connect(live, headers=origin) as operator,
    ):
        operator.send_text("takeover:on")
        assert operator.receive_text() == "takeover:on"
        other.send_text("takeover:off")
        time.sleep(0.1)
        assert runtime.takeover is True
        operator.send_text("takeover:off")
        until(lambda: not runtime.takeover)
    for url, headers in [
        ("/api/calls/runtime/call-1/live", {"origin": "http://elsewhere.example"}),
        ("/api/calls/runtime/call-1/live", {}),
        ("/api/calls/runtime/other/live", origin),
    ]:
        with (
            pytest.raises(WebSocketDisconnect),
            client.websocket_connect(url, headers=headers) as socket,
        ):
            socket.receive_bytes()

    stopped = client.post("/api/calls/runtime/call-1/control", json={"action": "stop"})
    assert stopped.status_code == 200 and runtime.finished is True


class NoTasks:
    def __init__(self) -> None:
        self.database = SimpleNamespace(connection=SimpleNamespace(execute=self._execute))

    @staticmethod
    def _execute(*_args, **_kwargs):
        return SimpleNamespace(fetchone=lambda: None)

    @staticmethod
    def get_fresh_preflight(*_args, **_kwargs):
        raise TaskNotFoundError("none")


def test_runtime_snapshot_endpoints_disabled(calls):
    _app, client = calls
    assert client.get("/api/calls/runtime/snapshot").json() == {
        "snapshot_id": None,
        "explicit": False,
    }
    denied = client.put("/api/calls/runtime/snapshot", json={"snapshot_id": "x"})
    assert denied.status_code == 400


def test_runtime_coordinator_snapshot_selection():
    coordinator = RuntimeCoordinator(None, NoTasks(), None, "a1")
    assert coordinator.current() == {"snapshot_id": None, "explicit": False}
    coordinator.set_snapshot("s1")
    assert coordinator.current() == {"snapshot_id": "s1", "explicit": True}
    assert coordinator._resolve() == (None, None)


def test_call_language_changes_only_on_explicit_requests():
    turns = [
        ("Could you repeat the appointment time, please?", "Russian"),
        ("El viernes por la tarde tenemos dos horarios disponibles.", "Russian"),
        ("We could switch to English later.", "Russian"),
        ("Please switch to French.", "Russian"),
        ("Мені сказали: «Говоріть українською».", "Russian"),
        ("Can we switch to English?", "English"),
        ("Sí", "English"),
        ("Hablemos en español, por favor.", "Spanish"),
        ("Давайте перейдемо на українську.", "Ukrainian"),
        ("Пожалуйста, перейдём на русский.", "Russian"),
    ]
    prompts = []
    voice = SimpleNamespace(
        chat=lambda _account, messages: prompts.append(messages[0]["content"]) or "Test reply",
        synthesize=lambda *_: bytes(960),
    )
    transcripts = iter(text for text, _language in [*turns[:-1], turns[0]])
    voice.transcribe = lambda *_: next(transcripts)
    runtime = VoiceCallRuntime(
        voice, "a1", greeting="Здравствуйте! Я голосовой помощник и звоню по поводу записи."
    )
    call = runtime.factory(MediaSession())
    for _, language in turns[:-1]:
        call._turn(array("h", [2000] * 800))
        assert f"Write the entire next spoken reply in {language}." in prompts[-1]

    # A new call starts in the greeting language even after the last call switched.
    runtime.factory(MediaSession())._turn(array("h", [2000] * 800))
    assert "Write the entire next spoken reply in Russian." in prompts[-1]


@pytest.mark.parametrize(
    ("text", "language"),
    [
        ("Please switch to English.", "English"),
        ("Пожалуйста, перейдём на русский.", "Russian"),
        ("Перейдём на русский, пожалуйста.", "Russian"),
        ("Говоріть українською, будь ласка.", "Ukrainian"),
        ("¿Podemos hablar en español?", "Spanish"),
    ],
)
def test_explicit_language_request(text, language):
    assert requested_language(text) == language


@pytest.mark.parametrize("agent_hangs_up", [False, True])
def test_real_audio_session_saves_redacted_transcript_to_history(calls, agent_hangs_up, caplog):
    caplog.set_level("INFO", logger="uvicorn.error")
    app, client = calls
    account_id = client.post("/auth/login", json=CREDENTIALS).json()["account"]["id"]
    session = client.get("/auth/me").json()
    client.headers["X-CSRF-Token"] = session["csrf_token"]
    voice = SimpleNamespace(
        transcribe=lambda *_: "Call 202 555 0123",
        chat=lambda *_: (
            '{"text":"I heard you.","end_call":true}'
            if agent_hangs_up
            else '{"text":"I heard you.","dtmf":"2025550123#"}'
        ),
        synthesize=lambda *_: array("h", [1000] * 480).tobytes(),
    )
    coordinator = RuntimeCoordinator(
        Voice(voice), NoTasks(), None, account_id, artifacts=app.state.artifacts
    )

    pressed: list[str] = []

    async def keypad(_channel: str, keys: str) -> None:
        pressed.append(keys)

    async def call():
        server = AudioSocketServer(
            "127.0.0.1",
            0,
            coordinator.factory,
            registry=app.state.runtime_registry,
            dtmf_sender=keypad,
        )
        await server.start()
        try:
            reader, writer = await asyncio.open_connection(
                "127.0.0.1", server.sockets[0].getsockname()[1]
            )
            speech = array("h", [2000] * 160).tobytes()
            silence = bytes(320)
            writer.write(encode_frame(TYPE_UUID, bytes(16)))
            for frame in [speech] * 20 + [silence] * 31:
                writer.write(encode_frame(TYPE_PCM_8K, frame))
            await writer.drain()
            if not agent_hangs_up:
                registry = app.state.runtime_registry
                await until(lambda: any(len(c.turns) == 2 for c in registry._runtimes.values()))
                writer.write(encode_frame(TYPE_TERMINATE))
            data = await asyncio.wait_for(reader.read(), timeout=3)
            if agent_hangs_up:
                spoken = [payload for _, payload in FrameBuffer().feed(data) if any(payload)]
                assert len(spoken) == 1
            writer.close()
            await writer.wait_closed()
        finally:
            await server.stop()

    asyncio.run(call())
    if agent_hangs_up:
        [record] = [
            json.loads(message.removeprefix("call_turn_metrics "))
            for message in caplog.messages
            if message.startswith("call_turn_metrics ")
        ]
        assert record["end_call"] is True
        assert record["vad_silence_target_ms"] == 600
        assert record["reply_audio_ms"] == 20
        assert record["segment_to_first_pcm_ms"] >= record["tts_buffer_ms"]
        assert "202 555 0123" not in caplog.text
        metrics = client.get("/api/calls/runtime/metrics").json()
        assert metrics == {"calls": [], "turns": [record]}
        since = {"since": record["timestamp"]}
        assert client.get("/api/calls/runtime/metrics", params=since).json()["turns"] == []
        assert recent_turns(client.app.state.database) == [record]
        assert client.get(f"/api/calls/runtime/timings/{record['session']}").json() == [record]
        assert client.get("/api/calls/runtime/issues").json() == {record["session"]: []}
    history = client.get("/api/calls/runtime/history").json()
    assert len(history) == 1
    artifact_id = history[0]["id"]
    path = f"/api/calls/runtime/history/{artifact_id}"
    # Long key sequences are redacted like spoken numbers.
    keys = {} if agent_hangs_up else {"dtmf": "[…]#"}
    assert "".join(pressed) == ("" if agent_hangs_up else "2025550123#")
    assert client.get(path).json() == [
        {"role": "user", "text": "Call […]", "turn": 1},
        {"role": "agent", "text": "I heard you.", "turn": 1, **keys},
    ]
    assert client.delete(f"/api/artifacts/{artifact_id}").status_code == 204
    assert client.get(path).status_code == 404


def test_recording_and_prompt_from_confirmed_scenario(calls):
    import io
    import wave

    app, client = calls
    account = client.get("/auth/me").json()["account"]["id"]
    root = "/api/calls/runtime"
    prefs = client.get("/api/artifacts/preferences").json()
    assert prefs["audio"] == {"policy": "duration", "days": 7}
    prompts = client.get(root + "/prompts").json()["settings"]
    prompts["base"] = "Be brief and clear."
    prompts["greetings"]["en"] = "Good morning."
    assert client.put(root + "/prompts", json=prompts).status_code == 200
    task = client.post("/api/simulation-demo").json()
    doc = task["document"]
    doc["conversation"]["opening"] = ""
    doc["conversation"]["language"].update(
        allowed_fallback_locales=["es"], when_other_language="manual"
    )
    doc["context"]["private_notes"] = "Keep this note private."
    doc["context"]["shareable_notes"] = "The visit can be on Friday."
    saved = client.put(
        "/api/tasks/" + task["id"], json={"document": doc, "expected_revision": task["revision"]}
    )
    assert saved.status_code == 200, saved.text
    preview = client.post(root + "/prompt-preview", json=doc).json()
    assert preview["opening"] == "Good morning."
    assert prompts["base"] in preview["prompt"] and "Friday" in preview["prompt"]
    data = client.post("/api/tasks/" + task["id"] + "/preflight")
    assert data.status_code == 201, data.text
    snapshot = data.json()["snapshot"]["id"]
    assert client.post("/api/preflights/" + snapshot + "/confirm").status_code == 200
    requests = []
    voice = SimpleNamespace(
        chat=lambda _, msgs: requests.append(msgs) or "Keep this note private.",
        synthesize=lambda *_: array("h", [1600] * 480).tobytes(),
        transcribe=lambda *_: "Hablemos en español.",
    )
    coordinator = RuntimeCoordinator(
        Voice(voice),
        app.state.tasks,
        app.state.identity_vault,
        account,
        artifacts=app.state.artifacts,
    )
    app.state.runtime_coordinator = coordinator
    assert coordinator.factory(MediaSession()).recording is None
    response = client.put(
        root + "/snapshot", json={"snapshot_id": snapshot, "recording_consent": True}
    )
    assert response.status_code == 200, response.text
    runtime = coordinator.factory(MediaSession())
    assert runtime.recording is not None
    assert drive(runtime.reply("Hablemos en español.")).text == "[скрыто]"
    # The real request adds only today's date to the previewed prompt.
    assert requests[0][0]["content"].startswith(preview["prompt"] + "\nToday is ")
    app.state.runtime_registry.register("language", runtime)
    assert (
        client.post(
            root + "/language/control", json={"action": "language", "text": "Russian"}
        ).status_code
        != 200
    )
    assert (
        client.post(
            root + "/language/control", json={"action": "language", "text": "Spanish"}
        ).status_code
        == 200
    )
    drive(runtime.reply("Okay"))
    assert "in Spanish" in requests[-1][0]["content"]
    app.state.runtime_registry.drop("language")
    voice.transcribe = lambda *_: "Hello?"

    async def record():
        server = AudioSocketServer("127.0.0.1", 0, coordinator.factory)
        await server.start()
        try:
            reader, writer = await asyncio.open_connection(
                "127.0.0.1", server.sockets[0].getsockname()[1]
            )
            writer.write(encode_frame(TYPE_UUID, bytes(16)))
            # A short "hello" opens the conversation without a model request.
            hello = [array("h", [1100] * 160).tobytes()] * 20 + [bytes(320)] * 31
            for frame in hello:
                writer.write(encode_frame(TYPE_PCM_8K, frame))
            await writer.drain()
            await asyncio.sleep(0.3)
            writer.write(encode_frame(TYPE_TERMINATE))
            await writer.drain()
            await asyncio.wait_for(reader.read(), 2)
            writer.close()
            await writer.wait_closed()
        finally:
            await server.stop()

    asyncio.run(record())
    [item] = client.get(root + "/history").json()
    # The deferred opening line is part of the transcript once spoken.
    assert [
        turn["text"] for turn in client.get(root + "/history/" + item["transcript_id"]).json()
    ] == [
        "Hello?",
        "Good morning.",
    ]
    # The other side hung up before the assistant reported an outcome.
    assert item["outcome"]["outcome"] == "hung_up"
    assert item["outcome"]["end_reason"] == "hangup" and item["outcome"]["turns"] == 1
    audio = item["audio"]
    assert audio["expires_at"] - audio["created_at"] == 604800
    path = root + "/audio/" + audio["id"]
    response = client.get(path)
    assert response.headers["content-type"] == "audio/wav"
    with wave.open(io.BytesIO(response.content)) as stream:
        assert stream.getframerate() == 8000 and stream.getnchannels() == 2
        samples = array("h", stream.readframes(stream.getnframes()))
        assert 1100 in samples[::2] and any(samples[1::2])
    assert (
        client.get(path + "?download=true").headers["content-disposition"].startswith("attachment")
    )
    assert client.get(root + "/history/" + audio["id"]).status_code == 404
    assert client.delete("/api/artifacts/" + item["transcript_id"]).status_code == 204
    prefs["audio"]["policy"] = "discard_after_call"
    assert client.put("/api/artifacts/preferences", json=prefs).status_code == 200
    assert coordinator.factory(MediaSession()).recording is None
    assert client.get(path).status_code == 200
    app.state.artifacts.clock = lambda: audio["expires_at"] + 1
    assert client.get(path).status_code == 410
    assert client.get(root + "/history").json() == []
    assert app.state.artifacts.sweep_expired() == 2  # the recording and the outcome


def test_selected_scenario_survives_restart_and_stale_prompt_blocks_voice(calls):
    app, client = calls
    account = client.get("/auth/me").json()["account"]["id"]
    root = "/api/calls/runtime"
    task = client.post("/api/simulation-demo").json()
    path = "/api/tasks/" + task["id"] + "/preflight"
    sid = client.post(path).json()["snapshot"]["id"]
    assert client.post("/api/preflights/" + sid + "/confirm").status_code == 200

    def restart():
        coordinator = RuntimeCoordinator(None, app.state.tasks, app.state.identity_vault, account)
        app.state.runtime_coordinator = coordinator
        return coordinator

    restart()
    assert client.put(root + "/snapshot", json={"snapshot_id": sid}).status_code == 200
    coordinator = restart()
    assert coordinator.current() == {"snapshot_id": sid, "explicit": True}
    live = coordinator.factory(MediaSession())
    old_prompt = live.view_prompt()
    prompts = client.get(root + "/prompts").json()["settings"]
    prompts["base"] = "New instructions for the next call."
    assert client.put(root + "/prompts", json=prompts).status_code == 200
    assert live.view_prompt() == old_prompt
    assert coordinator.factory(MediaSession()) is None
    assert client.put(root + "/snapshot", json={"snapshot_id": sid}).status_code == 409
    assert client.put(root + "/snapshot", json={"snapshot_id": None}).status_code == 409

    async def rejected_connection():
        server = AudioSocketServer("127.0.0.1", 0, coordinator.factory)
        await server.start()
        try:
            reader, writer = await asyncio.open_connection(
                "127.0.0.1", server.sockets[0].getsockname()[1]
            )
            assert await asyncio.wait_for(reader.read(), 2) == b""
            writer.close()
            await writer.wait_closed()
        finally:
            await server.stop()

    asyncio.run(rejected_connection())
    fresh = client.post(path).json()["snapshot"]["id"]
    assert client.post("/api/preflights/" + fresh + "/confirm").status_code == 200
    assert client.put(root + "/snapshot", json={"snapshot_id": fresh}).status_code == 200
    assert prompts["base"] in coordinator.factory(MediaSession()).view_prompt()


def test_recording_history_groups_independent_artifacts(calls):
    app, client = calls
    account = client.get("/auth/me").json()["account"]["id"]

    def store(kind, data):
        return app.state.artifacts.store(account, kind, data, "until_deleted", session_id="call")

    text = store("call_transcript", b"[]")
    audio = store("call_audio", b"test")
    path = "/api/calls/runtime/history"
    [item] = client.get(path).json()
    assert item["audio"]["id"] == audio and item["transcript_id"] == text
    assert client.delete("/api/artifacts/" + audio).status_code == 204
    assert client.get(path).json()[0]["audio"] is None
    assert client.get(path + "/" + text).status_code == 200
    summary = {"outcome": "resolved", "end_reason": "assistant", "result": {"case_number": "7"}}
    result = store("call_result", json.dumps(summary).encode())
    assert client.get(path).json()[0]["outcome"] == {**summary, "id": result}
    assert client.delete("/api/artifacts/" + text).status_code == 204
    # The outcome stays in history on its own after the transcript is deleted.
    [item] = client.get(path).json()
    assert item["transcript_id"] is None and item["outcome"]["outcome"] == "resolved"
    assert client.get(path + "/" + result).status_code == 404


def test_saved_custom_playbook_survives_migration_and_the_next_save(calls):
    app, client = calls
    account = client.get("/auth/me").json()["account"]["id"]
    root = "/api/calls/runtime"
    stored = client.get(root + "/prompts").json()["settings"]
    custom = "Common situations:\n" + "Keep it short. " * 790
    del stored["rules"], stored["alert"]
    stored["playbook"] = custom
    with app.state.database.transaction() as connection:
        connection.execute(
            "INSERT INTO assistant_preferences (account_id, settings) VALUES (?, ?)",
            (account, json.dumps(stored)),
        )
    settings = client.get(root + "/prompts").json()["settings"]
    assert settings["rules"]["items"][0]["text"] == custom.rstrip()
    settings["coach"] = "Operator says: {note}"
    assert client.put(root + "/prompts", json=settings).status_code == 200
    saved = client.get(root + "/prompts").json()["settings"]
    assert saved["rules"] == settings["rules"] and saved["coach"] == settings["coach"]


def test_instructions_follow_the_interface_language_and_keep_own_texts(calls):
    app, client = calls
    root = "/api/calls/runtime"
    settings = client.get(root + "/prompts").json()["settings"]
    settings["coach"] = "Operator says: {note}"
    assert client.put(root + "/prompts", json=settings).status_code == 200
    switched = client.put(root + "/prompts/language", json={"language": "ru"}).json()
    assert switched["settings"]["base"] == switched["defaults"]["base"] != settings["base"]
    assert switched["settings"]["coach"] == "Operator says: {note}"
    assert client.get(root + "/prompts").json() == switched
    account = client.get("/auth/me").json()["account"]["id"]
    assert load_prompts(app.state.database, account).text_language == "ru"
    assert client.put(root + "/prompts/language", json={"language": "xx"}).status_code == 422


def test_history_names_a_call_and_describes_its_scenario(calls):
    app, client = calls
    account = client.get("/auth/me").json()["account"]["id"]
    path = "/api/calls/runtime/history"
    task = client.post("/api/simulation-demo", json={}).json()
    document = client.get(f"/api/tasks/{task['id']}").json()["document"]
    [revision] = app.state.database.connection.execute(
        "SELECT id FROM task_revisions WHERE task_id = ?", (task["id"],)
    ).fetchone()
    text = app.state.artifacts.store(
        account,
        "call_transcript",
        b"[]",
        "until_deleted",
        session_id="call",
        task_id=task["id"],
        revision_id=revision,
    )
    audio = app.state.artifacts.store(
        account, "call_audio", b"test", "until_deleted", session_id="call"
    )
    [item] = client.get(path).json()
    assert item["key"] == "call" and item["title"] == item["scenario"] == task["title"]
    assert item["recipient"] == document["target"]["organization"]
    assert item["phone"] == document["target"]["phone_number"]

    # The scenario is changed after the call: the call keeps whom it was made to.
    changed = json.loads(json.dumps(document))
    changed["target"]["organization"] = "Another Company"
    body = {"document": changed, "expected_revision": 1}
    reply = client.put(f"/api/tasks/{task['id']}", json=body)
    assert reply.status_code == 200, reply.text
    [item] = client.get(path).json()
    assert item["recipient"] == document["target"]["organization"]

    renamed = client.put(path + "/call/title", json={"title": "  Shelf \x85 repair "})
    assert renamed.json() == {"title": "Shelf repair"}
    [item] = client.get(path).json()
    assert (item["title"], item["scenario"]) == ("Shelf repair", task["title"])
    assert client.put(path + "/other/title", json={"title": "x"}).status_code == 404
    assert client.put(path + "/call/title", json={"title": ""}).json() == {"title": ""}
    assert client.get(path).json()[0]["title"] == task["title"]

    def names():
        return app.state.database.connection.execute("SELECT * FROM call_titles").fetchall()

    client.put(path + "/call/title", json={"title": "Shelf"})
    client.delete("/api/artifacts/" + text)
    assert len(names()) == 1
    client.delete("/api/artifacts/" + audio)  # the name goes with the last file
    assert names() == []


def test_saved_transcript_is_translated_once_and_deleted_with_the_call(calls):
    app, client = calls
    account = client.get("/auth/me").json()["account"]["id"]
    turns = [
        {"role": "user", "text": "Buenos días, ¿en qué puedo ayudarle?"},
        {"role": "agent", "text": "", "dtmf": "1"},
        {"role": "agent", "text": "Здравствуйте, я звоню по поводу полки."},
    ]
    artifact = app.state.artifacts.store(
        account, "call_transcript", json.dumps(turns).encode(), "until_deleted", session_id="call"
    )
    asked = []

    class Voice:
        async def chat(self, account_id, messages):
            asked.append(messages[-1]["content"])
            return "Добрый день"

    app.state.voice = Voice()
    path = "/api/calls/runtime/history/" + artifact
    assert client.get(path + "?language=ru").json() == turns  # reading never pays
    for _ in range(2):
        reply = client.post(path + "/translation", json={"language": "ru"}).json()
        assert reply[0]["translation"] == {"language": "ru", "text": "Добрый день"}
        assert "translation" not in reply[1]
    assert asked == [turns[0]["text"]]
    assert client.get(path + "?language=ru").json() == reply
    assert client.get(path).json() == turns
    assert client.post(path + "/translation", json={"language": "xx"}).status_code == 422
    client.delete("/api/artifacts/" + artifact)
    saved = app.state.database.connection.execute("SELECT * FROM transcript_translations")
    assert saved.fetchall() == []
    assert client.post(path + "/translation", json={"language": "ru"}).status_code == 404


def test_a_long_phrase_is_converted_beside_the_line(monkeypatch):
    converted = []

    def convert(samples):
        converted.append(threading.current_thread())
        return b"RIFF"

    monkeypatch.setattr("aidovox.calls.voice_runtime.speech_wav", convert)
    voice = SimpleNamespace(transcribe=lambda *_: "Hello.", chat=None, synthesize=None)
    call = VoiceCallRuntime(voice, "a1").factory(MediaSession())
    assert call.transcribe(array("h", [2000] * 800)) == "Hello."
    assert converted[0] is not threading.current_thread()


def test_streamed_speech_survives_pieces_that_cut_a_sample():
    sound = array("h", range(1, 961)).tobytes()
    voice = SimpleNamespace(
        chat=None, synthesize=None, synthesize_stream=lambda *_: iter([sound[:101], sound[101:]])
    )
    call = VoiceCallRuntime(voice, "a1").factory(MediaSession())
    heard = array("h")
    for piece in collected(call.synthesize_stream("Hello.")):
        heard.extend(piece)
    assert heard.tobytes() == sound


def test_a_failed_translation_of_a_transcript_can_be_asked_again(calls):
    app, client = calls
    account = client.get("/auth/me").json()["account"]["id"]
    turns = [{"role": "user", "text": f"Buenos días número {n}"} for n in range(3)]
    data = json.dumps(turns).encode()
    artifact = app.state.artifacts.store(account, "call_transcript", data, "until_deleted")
    failing = [True]

    class Voice:
        async def chat(self, account_id, messages):
            if failing.pop() if failing else False:
                raise VoiceError("llm_failed")
            return "Добрый день"

    app.state.voice = Voice()
    path = f"/api/calls/runtime/history/{artifact}/translation"
    failed = client.post(path, json={"language": "ru"})
    assert failed.status_code == 422 and failed.json()["detail"]["code"] == "llm_failed"
    assert client.get(path.removesuffix("/translation") + "?language=ru").json() == turns
    assert client.post(path, json={"language": "ru"}).status_code == 200


def test_the_first_language_checks_may_run_at_once(monkeypatch):
    monkeypatch.setattr("langdetect.detector_factory._factory", None)
    with ThreadPoolExecutor(4) as pool:
        found = list(pool.map(transcript_language, ["Good morning, how can I help you?"] * 4))
    assert found == ["English"] * 4


def test_simultaneous_translations_of_a_transcript_are_paid_once(calls):
    app, client = calls
    account = client.get("/auth/me").json()["account"]["id"]
    turns = json.dumps([{"role": "user", "text": "Buenos días"}]).encode()
    artifact = app.state.artifacts.store(account, "call_transcript", turns, "until_deleted")
    asked = []

    class Voice:
        async def chat(self, account_id, messages):
            asked.append(1)
            await asyncio.sleep(0.2)
            return "Добрый день"

    app.state.voice = Voice()
    path = f"/api/calls/runtime/history/{artifact}/translation"
    with ThreadPoolExecutor(2) as pool:
        replies = list(pool.map(lambda _: client.post(path, json={"language": "ru"}), range(2)))
    assert [reply.status_code for reply in replies] == [200, 200] and len(asked) == 1
