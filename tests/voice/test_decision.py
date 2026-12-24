from __future__ import annotations

import json

import httpx
import pytest
from support.scripted_call import Plain

from aidovox.storage.database import MIGRATIONS, Database
from aidovox.voice import service as service_module
from aidovox.voice.adapters import SystemOneAdapter, build_adapter
from aidovox.voice.contracts import ComponentProfileView, ComponentProfileWrite, VoiceError
from aidovox.voice.service import VoiceService

QUESTIONS = {"open": {"type": "noul", "instructions": "Is the shop open?"}}

ACCOUNT = (
    "INSERT INTO accounts(id, username, username_normalized, password_hash, role, status, "
    "created_at, updated_at) VALUES ('a', 'a', 'a', 'x', 'administrator', 'active', 'c', 'u')"
)


def adapter(handler, base_url="https://example.invalid/v1", token="synthetic-key"):
    profile = ComponentProfileView(
        component="decision", adapter="systemone", model_id="synthetic", base_url=base_url
    )
    return Plain(SystemOneAdapter(profile, token, httpx.MockTransport(handler)))


def answer(value):
    return lambda request: httpx.Response(
        200,
        json={
            "answers": {name: {"noul": value} for name in json.loads(request.content)["questions"]}
        },
    )


@pytest.mark.parametrize("address", ["http://127.0.0.1:1", "http://127.0.0.1:1/v1/"])
def test_questions_go_to_the_common_endpoint(address):
    seen = []

    def handler(request):
        seen.append(request)
        return answer(0.8)(request)

    assert adapter(handler, address).decide({"text": "Open"}, QUESTIONS) == {"open": 0.8}
    assert str(seen[0].url) == "http://127.0.0.1:1/v1/systemone"
    assert seen[0].headers["authorization"] == "Bearer synthetic-key"
    body = json.loads(seen[0].content)
    assert body == {"model": "synthetic", "state": {"text": "Open"}, "questions": QUESTIONS}


@pytest.mark.parametrize(
    "reply", [{}, {"answers": {}}, {"answers": {"open": {"noul": 7}}}, {"answers": None}, []]
)
def test_an_unusable_answer_is_a_failure_not_a_no(reply):
    with pytest.raises(VoiceError, match="protocol"):
        adapter(lambda _: httpx.Response(200, json=reply)).decide({}, QUESTIONS)


def test_probe_reports_safe_codes():
    assert adapter(answer(0.9)).probe().health.ok
    assert adapter(lambda _: httpx.Response(401)).probe().health.code == "auth"
    assert adapter(lambda _: httpx.Response(200, text="hi")).probe().health.code == "protocol"
    assert adapter(answer(1), base_url=None).probe().health.code == "not_configured"

    def refuse(request):
        raise httpx.ConnectError("no", request=request)

    assert adapter(refuse).probe().health.code == "connect"


@pytest.fixture
def service(tmp_path, monkeypatch):
    database = Database(tmp_path / "test.sqlite3")
    database.open()
    with database.transaction() as connection:
        connection.execute(ACCOUNT)
    sent = []

    def build(component, profile, token=None, _transport=None):
        def handler(request):
            sent.append(request)
            return answer(0.9)(request)

        return build_adapter(component, profile, token, httpx.MockTransport(handler))

    monkeypatch.setattr(service_module, "build_adapter", build)
    yield Plain(VoiceService(database, tmp_path / "secrets")), sent
    database.close()


def write(base_url, token=None, kind="external_endpoint"):
    return ComponentProfileWrite(
        source_kind=kind, adapter="systemone", model_id="m", base_url=base_url, token=token
    )


def test_a_decision_model_is_optional_and_can_be_turned_off(service):
    voice, _ = service
    with pytest.raises(VoiceError, match="decision_not_active"):
        voice.decide("a", {}, QUESTIONS)
    voice.save_profile("a", "decision", write("https://example.invalid/v1", "key-one"))
    assert voice.test_profile("a", "decision").state == "tested"
    assert voice.activate_profile("a", "decision").active
    assert voice.decide("a", {}, QUESTIONS) == {"open": 0.9}
    assert not voice.deactivate_profile("a", "decision").active
    with pytest.raises(VoiceError, match="decision_not_active"):
        voice.decide("a", {}, QUESTIONS)
    assert voice.activate_profile("a", "decision").active  # without entering the key again


def test_a_key_is_never_sent_to_another_service(service):
    voice, sent = service
    voice.save_profile("a", "decision", write("https://example.invalid/v1", "key-one"))
    with pytest.raises(VoiceError, match="credential_required"):
        voice.save_profile("a", "decision", write("https://other.invalid/v1"))
    view = voice.save_profile(
        "a", "decision", write("http://127.0.0.1:11434/v1", kind="local_endpoint")
    )
    assert not view.credential_configured
    voice.test_profile("a", "decision")
    assert "authorization" not in sent[-1].headers
    assert not list((voice.secret_dir / "voice").glob("*decision*"))


def test_another_port_is_another_service(service):
    voice, _ = service
    voice.save_profile("a", "decision", write("https://decisions.lan:8443/v1", "key-one"))
    assert voice.save_profile(
        "a", "decision", write("https://decisions.lan:8443/v2")
    ).credential_configured
    assert not voice.save_profile(
        "a", "decision", write("https://decisions.lan:9000/v1")
    ).credential_configured


def test_a_slow_check_is_not_repeated_after_a_call(service, monkeypatch):
    voice, _ = service
    voice.save_profile("a", "decision", write("http://127.0.0.1:1/v1", kind="local_endpoint"))
    voice.test_profile("a", "decision")
    voice.activate_profile("a", "decision")
    asked = []

    def hang(_self, _state, _questions):
        asked.append(1)
        raise httpx.ReadTimeout("slow")

    monkeypatch.setattr(SystemOneAdapter, "decide", hang)
    with pytest.raises(VoiceError, match="decision_failed"):
        voice.for_calls().decide("a", {}, QUESTIONS)
    assert len(asked) == 1


def test_a_server_in_the_local_network_needs_no_key(service):
    voice, _ = service
    voice.save_profile("a", "decision", write("http://decisions.lan:8000/v1"))
    assert voice.test_profile("a", "decision").state == "tested"
    with pytest.raises(VoiceError, match="credential_required"):
        voice.save_profile("a", "decision", write("https://decisions.example.com/v1"))
    # The same for every model.
    voice.save_profile("a", "llm", write("http://decisions.lan:8000/v1"))


def test_migration_keeps_profiles_and_samples(tmp_path, monkeypatch):
    path = tmp_path / "old.sqlite3"
    old = Database(path)
    with monkeypatch.context() as patch:
        patch.setattr(
            "aidovox.storage.database.MIGRATIONS", tuple(m for m in MIGRATIONS if m[0] < 27)
        )
        old.open()
    with old.transaction() as connection:
        connection.execute(ACCOUNT)
        connection.execute(
            "INSERT INTO voice_component_profiles(account_id, component, source_kind, adapter, "
            "model_id, base_url, timeout_seconds, credential_ref, state, active, created_at, "
            "updated_at, voice) VALUES ('a', 'tts', 'external_endpoint', 'openai_compatible', 'm', "
            "'https://example.invalid', 7, 'ref', 'active', 1, 'c', 'u', 'george')"
        )
        connection.execute(
            "INSERT INTO voice_latency_samples(account_id, component, metric, value_ms, created_at)"
            " VALUES ('a', 'tts', 'tts_total', 5, 1)"
        )
    tables = ("voice_component_profiles", "voice_latency_samples")
    before = [dict(old.connection.execute(f"SELECT * FROM {name}").fetchone()) for name in tables]
    old.close()
    new = Database(path)
    new.open()
    after = [dict(new.connection.execute(f"SELECT * FROM {name}").fetchone()) for name in tables]
    assert after[0].pop("via_browser") == 0
    assert after == before
    new.close()


def test_migration_turns_off_models_the_app_used_to_run_itself(tmp_path, monkeypatch):
    path = tmp_path / "old.sqlite3"
    old = Database(path)
    with monkeypatch.context() as patch:
        kept = tuple(m for m in MIGRATIONS if m[0] < 30)
        patch.setattr("aidovox.storage.database.MIGRATIONS", kept)
        old.open()
    with old.transaction() as connection:
        connection.execute(ACCOUNT)
        for component, adapter in (("stt", "faster_whisper"), ("llm", "openai_compatible")):
            connection.execute(
                "INSERT INTO voice_component_profiles(account_id, component, source_kind, "
                "adapter, model_id, timeout_seconds, state, active, created_at, updated_at) "
                "VALUES ('a', ?, 'local_worker', ?, 'm', 30, 'active', 1, 'c', 'u')",
                (component, adapter),
            )
    old.close()
    new = Database(path)
    new.open()
    voice = VoiceService(new, tmp_path / "secrets")
    assert (voice.is_active("a", "stt"), voice.is_active("a", "llm")) == (False, True)
    status = next(c for c in voice.status("a").components if c.component == "stt")
    assert (status.state, status.health.code) == ("failed", "unsupported_source")
    new.close()
