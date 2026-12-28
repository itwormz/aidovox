from __future__ import annotations

import asyncio
import sqlite3
from contextlib import contextmanager

import httpx
import pytest

from aidovox.storage.database import Database
from aidovox.voice.balances import BalanceError, BalanceService, BalanceSettings

KEY = "synthetic-key"
MANAGER = "synthetic-manager"


class Voice:
    def __init__(self, *accounts: tuple[str, str, str]) -> None:
        self.accounts = list(accounts)

    def cloud_accounts(self, _account: str) -> list[tuple[str, str, str]]:
        return self.accounts


class Providers:
    """Fictional providers; ``usage`` is what the OpenRouter key has spent."""

    def __init__(self) -> None:
        self.usage = 3.0
        self.limit: float | None = None
        self.credits: httpx.Response | Exception | None = None  # instead of the usual reply
        self.requests: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(str(request.url))
        token = request.headers.get("Authorization", "").removeprefix("Bearer ")
        path = request.url.host + request.url.path
        if path == "openrouter.ai/api/v1/key":
            data = {"usage": self.usage, "usage_daily": 1, "usage_monthly": 2}
            data |= {"limit": self.limit, "limit_remaining": self.limit}
            return httpx.Response(200, json={"data": data})
        if path == "openrouter.ai/api/v1/credits":
            if token != MANAGER:
                return httpx.Response(403)
            if isinstance(self.credits, Exception):
                raise self.credits
            if self.credits is not None:
                return self.credits
            return httpx.Response(200, json={"data": {"total_credits": 20, "total_usage": 12}})
        if path == "api.telnyx.com/v2/balance":
            data = {"balance": "0.50", "available_credit": "0.50", "currency": "EUR"}
            return httpx.Response(200, json={"data": data})
        if path == "api.elevenlabs.io/v1/user/subscription":
            assert request.headers["xi-api-key"] == "eleven"
            return httpx.Response(200, json={"character_count": 400, "character_limit": 10000})
        return httpx.Response(500)


@pytest.fixture
def make(tmp_path):
    database = Database(tmp_path / "test.sqlite3")
    database.open()
    columns = {row[1]: row for row in database.connection.execute("PRAGMA table_info(accounts)")}
    required = [name for name, row in columns.items() if row[3] and row[4] is None]
    values = {name: "synthetic" for name in {*required, "id"}} | {"id": "account"}
    database.connection.execute("PRAGMA ignore_check_constraints = ON")
    database.connection.execute(
        f"INSERT INTO accounts({', '.join(values)}) VALUES ({', '.join('?' * len(values))})",
        tuple(values.values()),
    )
    database.connection.commit()
    providers = Providers()

    def build(voice: Voice, telnyx: str | None = None) -> BalanceService:
        return BalanceService(
            database,
            tmp_path / "secrets",
            voice,
            lambda: telnyx,
            transport=httpx.MockTransport(providers),
        )

    yield build, providers
    database.close()


def report(service: BalanceService, refresh: bool = True):
    return asyncio.run(service.report("account", refresh=refresh))


def save(service: BalanceService, **settings) -> None:
    asyncio.run(service.update("account", "openrouter.ai", BalanceSettings(**settings)))


def openrouter(*components: str) -> Voice:
    return Voice(*((component, "openrouter.ai", KEY) for component in components))


def amounts(view) -> dict[str, float]:
    return {amount.kind: amount.remaining for amount in view.amounts}


def test_one_account_is_listed_once_for_all_its_models(make):
    build, _ = make
    telnyx, router = report(build(openrouter("stt", "llm", "tts"), "token"))
    assert (telnyx.title, telnyx.unit, amounts(telnyx)) == ("Telnyx", "EUR", {"account": 0.5})
    assert telnyx.low
    assert router.components == ["stt", "llm", "tts"]
    assert router.amounts == []
    assert router.spending.total == 3
    assert not router.low


def test_other_providers_and_separate_keys_get_their_own_lines(make):
    build, _ = make
    voice = Voice(
        ("stt", "openrouter.ai", KEY),
        ("llm", "openrouter.ai", "other"),
        ("tts", "api.elevenlabs.io", "eleven"),
    )
    first, second, eleven = report(build(voice))
    assert (first.id, second.id) == ("openrouter.ai:stt", "openrouter.ai:llm")
    assert (eleven.unit, amounts(eleven)) == ("characters", {"account": 9600})
    (unknown,) = report(build(Voice(("llm", "models.example.com", KEY))))
    assert unknown.problem == "not_supported"
    assert unknown.title == "models.example.com"


def test_virtual_balance_counts_what_the_key_spends(make):
    build, providers = make
    voice = openrouter("llm")
    service = build(voice)
    asyncio.run(service.update("account", "openrouter.ai", BalanceSettings(virtual_amount=8)))
    assert amounts(report(service)[0]) == {"virtual": 8}
    providers.usage = 10.5
    (view,) = report(service)
    assert amounts(view) == {"virtual": 0.5}
    assert view.low
    asyncio.run(service.update("account", "openrouter.ai", BalanceSettings(threshold=0.2)))
    assert not report(service)[0].low

    voice.accounts = [("llm", "openrouter.ai", "replaced")]
    (view,) = report(service)
    assert view.virtual_outdated and view.amounts == []

    asyncio.run(service.update("account", "openrouter.ai", BalanceSettings(virtual_amount=None)))
    (view,) = report(service)
    assert not view.virtual_outdated
    assert view.threshold == 0.2


def test_virtual_balance_needs_a_provider_that_reports_spending(make):
    build, _ = make
    service = build(Voice(("tts", "api.elevenlabs.io", "eleven")))
    with pytest.raises(BalanceError, match="virtual_not_supported"):
        settings = BalanceSettings(virtual_amount=8)
        asyncio.run(service.update("account", "api.elevenlabs.io", settings))
    with pytest.raises(BalanceError, match="not_found"):
        asyncio.run(service.update("account", "unknown", BalanceSettings(threshold=1)))


def test_management_key_is_optional_and_checked_before_saving(make):
    build, _ = make
    service = build(openrouter("llm"))
    with pytest.raises(BalanceError, match="management_key_rejected"):
        save(service, management_key="ordinary-key")
    assert not report(service)[0].management_key
    save(service, management_key=MANAGER)
    (view,) = report(service)
    assert view.management_key
    assert amounts(view) == {"account": 8}
    assert MANAGER not in view.model_dump_json()
    path = service._management_path("account")
    assert path.stat().st_mode & 0o077 == 0
    save(service, management_key=None)
    assert not path.exists()


def test_one_request_saves_everything_or_nothing(make):
    build, _ = make
    service = build(openrouter("llm"))
    everything = {"virtual_amount": 8, "threshold": 2}
    refused = BalanceSettings(**everything, management_key="ordinary-key")
    with pytest.raises(BalanceError, match="management_key_rejected"):
        asyncio.run(service.update("account", "openrouter.ai", refused))
    (view,) = report(service)
    assert (view.amounts, view.threshold, view.management_key) == ([], 1, False)

    saved = BalanceSettings(**everything, management_key=MANAGER)
    asyncio.run(service.update("account", "openrouter.ai", saved))
    (view,) = report(service)
    assert (amounts(view)["virtual"], view.threshold, view.management_key) == (8, 2, True)

    asyncio.run(service.update("account", "openrouter.ai", BalanceSettings(management_key=None)))
    (view,) = report(service)
    assert (amounts(view), view.management_key) == ({"virtual": 8}, False)


def test_a_failed_database_write_leaves_the_key_as_it_was(make):
    build, _ = make
    service = build(openrouter("llm"))
    trigger = "CREATE TRIGGER broken BEFORE UPDATE ON balance_settings BEGIN {} END"
    service.db.connection.execute(trigger.format("SELECT RAISE(ABORT, 'disk full');"))
    with pytest.raises(sqlite3.Error):
        save(service, threshold=2, management_key=MANAGER)
    assert not service._management_path("account").exists()


def test_a_failed_commit_brings_the_key_back(make):
    build, _ = make
    service = build(openrouter("llm"))
    save(service, management_key=MANAGER)
    whole = service.db.transaction

    @contextmanager
    def broken():
        with whole() as connection:
            yield connection
            raise sqlite3.OperationalError("disk full")

    service.db.transaction = broken
    with pytest.raises(sqlite3.Error):
        save(service, threshold=2, management_key=None)
    service.db.transaction = whole
    (view,) = report(service)
    assert (view.threshold, view.management_key) == (1, True)


def test_a_blank_key_is_refused_and_deletes_nothing(make):
    build, _ = make
    service = build(openrouter("llm"))
    save(service, management_key=MANAGER)
    with pytest.raises(BalanceError, match="management_key_rejected"):
        save(service, management_key=" " * 8)
    assert report(service)[0].management_key


def test_a_busy_provider_does_not_make_the_key_wrong(make):
    build, providers = make
    providers.credits = httpx.Response(429)
    with pytest.raises(httpx.HTTPStatusError):
        save(build(openrouter("llm")), management_key=MANAGER)


def test_a_report_started_before_a_save_is_not_cached(make):
    build, _ = make
    service = build(openrouter("llm"))
    view = service._view

    async def saved_meanwhile(account, source):
        old = await view(account, source)
        service._view = view
        await service.update("account", source.id, BalanceSettings(threshold=7))
        return old

    service._view = saved_meanwhile
    report(service)
    assert report(service, refresh=False)[0].threshold == 7


def test_only_openrouter_takes_a_management_key(make):
    build, _ = make
    service = build(Voice(("tts", "api.elevenlabs.io", "eleven")))
    with pytest.raises(BalanceError, match="management_key_not_supported"):
        settings = BalanceSettings(management_key=MANAGER)
        asyncio.run(service.update("account", "api.elevenlabs.io", settings))


def test_key_limit_is_shown_and_reports_are_cached(make):
    build, providers = make
    providers.limit = 10
    service = build(openrouter("llm"))
    assert amounts(report(service)[0]) == {"key_limit": 10}
    asked = len(providers.requests)
    report(service, refresh=False)
    assert len(providers.requests) == asked


def test_settings_stay_with_their_key_when_other_keys_come_and_go(make):
    build, _ = make
    voice = openrouter("llm")
    service = build(voice)
    asyncio.run(service.update("account", "openrouter.ai", BalanceSettings(virtual_amount=8)))
    voice.accounts.insert(0, ("stt", "openrouter.ai", "second"))
    stt, llm = report(service)
    assert (stt.id, stt.amounts) == ("openrouter.ai:stt", [])
    assert (llm.id, amounts(llm)) == ("openrouter.ai", {"virtual": 8})

    asyncio.run(service.update("account", stt.id, BalanceSettings(threshold=5)))
    voice.accounts.pop()  # only the second key is left, now also for the model
    voice.accounts.append(("llm", "openrouter.ai", "second"))
    (left,) = report(service)
    assert (left.id, left.threshold) == ("openrouter.ai:stt", 5)

    voice.accounts = [("stt", "openrouter.ai", "third"), ("llm", "openrouter.ai", "second")]
    ids = [view.id for view in report(service)]
    assert len(set(ids)) == 2 and ids[1] == "openrouter.ai:stt"


@pytest.mark.parametrize(
    ("reply", "problem"),
    [
        (httpx.ConnectError("down"), "unreachable"),
        (httpx.Response(500), "unreachable"),
        (httpx.Response(200, json={"data": {}}), "unreachable"),
        (httpx.Response(200, json={"data": {"total_credits": None}}), "unreachable"),
        (httpx.Response(401), "management_key"),
    ],
)
def test_failed_account_credit_keeps_the_other_figures(make, reply, problem: str):
    build, providers = make
    service = build(openrouter("llm"))
    save(service, management_key=MANAGER)
    providers.limit, providers.credits = 0.5, reply
    (view,) = report(service)
    assert amounts(view) == {"key_limit": 0.5}
    assert view.low
    assert view.problem == problem


def test_unreachable_provider_is_a_note_not_an_error(make):
    build, _ = make
    service = build(openrouter("llm"))

    def broken(_request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down")

    service._transport = httpx.MockTransport(broken)
    assert report(service)[0].problem == "unreachable"


def test_balance_routes_need_an_administrator_and_a_csrf_token(instance):
    _app, client, *_ = instance
    assert client.get("/api/balances").json() == {"balances": []}
    path = "/api/balances/openrouter.ai"
    assert client.put(path, json={"threshold": 1}).status_code == 404
    token = client.headers.pop("X-CSRF-Token")
    assert client.put(path, json={"threshold": 1}).status_code == 403
    client.headers["X-CSRF-Token"] = token
    client.cookies.clear()
    assert client.get("/api/balances").status_code == 401
