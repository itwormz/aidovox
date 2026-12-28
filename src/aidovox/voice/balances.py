"""What is left on the accounts that calls are paid from: telephony and cloud models.

Providers differ: some report a balance, some only what a key has spent, most nothing.
For those that report spending, the user may set a "virtual" balance to count down from.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import os
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

import httpx
from pydantic import Field

from ..storage.database import Database
from ..storage.filesystem import ensure_private_directory, ensure_private_file
from ..tasks.schema import StrictModel
from .service import VoiceService

logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 8.0
CACHE_SECONDS = 60.0
OPENROUTER = "openrouter.ai"
ELEVENLABS = "api.elevenlabs.io"
TELNYX = "telnyx"
OPENROUTER_API = "https://openrouter.ai/api/v1"
ELEVENLABS_API = "https://api.elevenlabs.io/v1"
TITLES = {OPENROUTER: "OpenRouter", ELEVENLABS: "ElevenLabs", TELNYX: "Telnyx"}
BILLING_PAGES = {
    OPENROUTER: "https://openrouter.ai/settings/credits",
    ELEVENLABS: "https://elevenlabs.io/app/subscription",
    TELNYX: "https://portal.telnyx.com",
}
# Used until the user sets a threshold.
LOW_MONEY = 1.0
LOW_CHARACTERS = 1000.0


class BalanceError(ValueError):
    pass


class Amount(StrictModel):
    """``account``: the whole account; ``key_limit``: this key's own cap;
    ``virtual``: the user's starting amount minus what the key has spent since."""

    kind: Literal["account", "key_limit", "virtual"]
    remaining: float
    total: float | None = None
    since: str | None = None


class Spending(StrictModel):
    day: float | None = None
    month: float | None = None
    total: float


class BalanceView(StrictModel):
    id: str
    title: str
    components: list[str]
    unit: str = "USD"
    amounts: list[Amount] = []
    spending: Spending | None = None
    # Why there is no amount: auth, unreachable, not_supported.
    problem: str = ""
    # The key was replaced: spending of another key cannot be counted down.
    virtual_outdated: bool = False
    threshold: float
    low: bool = False
    billing_url: str | None = None
    can_set_virtual: bool = False
    can_add_management_key: bool = False
    management_key: bool = False


class BalanceSettings(StrictModel):
    threshold: float | None = Field(default=None, ge=0, le=1_000_000)
    # Starts counting from now; null removes the virtual balance.
    virtual_amount: float | None = Field(default=None, gt=0, le=1_000_000)
    # OpenRouter only; null deletes the saved key.
    management_key: str | None = Field(default=None, min_length=8, max_length=500)


@dataclass(frozen=True)
class Source:
    id: str
    provider: str
    components: tuple[str, ...]
    token: str

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(self.token.encode()).hexdigest()[:16]


def _number(value: object) -> float | None:
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


class BalanceService:
    def __init__(
        self,
        database: Database,
        secret_dir: Path,
        voice: VoiceService,
        telnyx_token: Callable[[], str | None],
        transport: httpx.AsyncBaseTransport | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.db = database
        self.directory = secret_dir / "balances"
        self.voice = voice
        self.telnyx_token = telnyx_token
        self.clock = clock
        self._transport = transport
        self._cache: dict[str, tuple[float, list[BalanceView]]] = {}
        self._saves: dict[str, int] = {}

    async def report(self, account_id: str, *, refresh: bool = False) -> list[BalanceView]:
        cached = self._cache.get(account_id)
        if cached and not refresh and self.clock() - cached[0] < CACHE_SECONDS:
            return cached[1]
        saves = self._saves.get(account_id)
        views = await asyncio.gather(
            *(self._view(account_id, source) for source in self._sources(account_id))
        )
        if saves == self._saves.get(account_id):  # otherwise it may hold the old settings
            self._cache[account_id] = (self.clock(), list(views))
        return list(views)

    def _changed(self, account_id: str) -> None:
        self._saves[account_id] = self._saves.get(account_id, 0) + 1
        self._cache.pop(account_id, None)

    async def update(self, account_id: str, source_id: str, settings: BalanceSettings) -> None:
        """Save the given fields only; nothing is saved when a provider refuses one of them."""
        source = self._source(account_id, source_id)
        replace_key = "management_key" in settings.model_fields_set
        if replace_key and source.provider != OPENROUTER:
            raise BalanceError("management_key_not_supported")
        changes: dict[str, object] = {}
        saved = self._saved(account_id, source_id)
        if saved is None or saved["virtual_amount"] is None:
            changes["virtual_key"] = source.fingerprint  # finds these settings again
        if "threshold" in settings.model_fields_set:
            changes["threshold"] = settings.threshold
        if "virtual_amount" in settings.model_fields_set:
            changes["virtual_amount"] = settings.virtual_amount
            changes["virtual_key"] = source.fingerprint
            if settings.virtual_amount is not None:
                if source.provider != OPENROUTER:
                    raise BalanceError("virtual_not_supported")
                spent = await self._openrouter("/key", source.token)
                usage = _number(spent.get("usage"))
                if usage is None:
                    raise BalanceError("virtual_not_supported")
                changes["virtual_usage"] = usage
                changes["virtual_at"] = datetime.now(UTC).isoformat()
        key = (settings.management_key or "").strip()
        if settings.management_key is not None and not key:  # only null deletes the saved one
            raise BalanceError("management_key_rejected")
        if key:
            try:
                await self._openrouter("/credits", key)  # refuse a key that cannot read it
            except httpx.HTTPStatusError as error:
                if error.response.status_code not in (401, 403):
                    raise
                raise BalanceError("management_key_rejected") from error
        previous = self._management_key(account_id) if replace_key else None
        stored = False
        try:
            with self.db.transaction() as connection:
                connection.execute(
                    "INSERT OR IGNORE INTO balance_settings(account_id, source) VALUES (?, ?)",
                    (account_id, source_id),
                )
                for column, value in changes.items():
                    connection.execute(
                        f"UPDATE balance_settings SET {column} = ?"  # noqa: S608
                        " WHERE account_id = ? AND source = ?",
                        (value, account_id, source_id),
                    )
                # Last, so that a failed write to the database leaves the key as it was.
                if replace_key:
                    stored = True
                    self._store_management_key(account_id, key)
        except Exception:
            if stored:  # the commit failed, or the file did after it was replaced
                self._store_management_key(account_id, previous or "")
            raise
        self._changed(account_id)

    def _store_management_key(self, account_id: str, token: str) -> None:
        """The optional OpenRouter key that may read the whole account's credit."""
        if not token:
            self._management_path(account_id).unlink(missing_ok=True)
            return
        ensure_private_directory(self.directory)
        path = self._management_path(account_id)
        temporary = path.with_suffix(".tmp")
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            os.write(descriptor, token.encode())
        finally:
            os.close(descriptor)
        os.replace(temporary, path)
        ensure_private_file(path)

    def _management_path(self, account_id: str) -> Path:
        return self.directory / f"{account_id}.openrouter-management.token"

    def _management_key(self, account_id: str) -> str | None:
        path = self._management_path(account_id)
        return path.read_text(encoding="utf-8").strip() or None if path.is_file() else None

    def _sources(self, account_id: str) -> list[Source]:
        """One source for each paid account, however many models use it."""
        sources = []
        if token := self.telnyx_token():
            sources.append(Source(TELNYX, TELNYX, ("telephony",), token))
        accounts: dict[tuple[str, str], list[str]] = {}
        for component, host, token in self.voice.cloud_accounts(account_id):
            accounts.setdefault((host, token), []).append(component)
        found = [
            Source(host, host, tuple(components), token)
            for (host, token), components in accounts.items()
        ]
        saved = {
            (row["source"].split(":")[0], row["virtual_key"]): row["source"]
            for row in self.db.connection.execute(
                "SELECT source, virtual_key FROM balance_settings"
                " WHERE account_id = ? AND virtual_key IS NOT NULL",
                (account_id,),
            )
        }
        # A key keeps the name its settings were saved under, whatever is added next to it.
        names = {s: name for s in found if (name := saved.get((s.provider, s.fingerprint)))}
        hosts = [source.provider for source in found]
        for source in found:
            if source not in names:
                # The same provider with several keys: tell them apart by what they serve.
                alone = hosts.count(source.provider) == 1
                name = source.provider if alone else f"{source.provider}:{source.components[0]}"
                taken = name in names.values()
                names[source] = f"{name}:{source.fingerprint}" if taken else name
        return sources + [replace(source, id=names[source]) for source in found]

    def _source(self, account_id: str, source_id: str) -> Source:
        for source in self._sources(account_id):
            if source.id == source_id:
                return source
        raise BalanceError("not_found")

    def _saved(self, account_id: str, source_id: str):
        return self.db.connection.execute(
            "SELECT * FROM balance_settings WHERE account_id = ? AND source = ?",
            (account_id, source_id),
        ).fetchone()

    async def _view(self, account_id: str, source: Source) -> BalanceView:
        saved = self._saved(account_id, source.id)
        characters = source.provider == ELEVENLABS
        threshold = saved["threshold"] if saved else None
        if threshold is None:
            threshold = LOW_CHARACTERS if characters else LOW_MONEY
        view = BalanceView(
            id=source.id,
            title=TITLES.get(source.provider, source.provider),
            components=list(source.components),
            unit="characters" if characters else "USD",
            threshold=threshold,
            billing_url=BILLING_PAGES.get(source.provider),
        )
        readers: dict[str, Callable[[], Awaitable[None]]] = {
            TELNYX: lambda: self._read_telnyx(view, source),
            ELEVENLABS: lambda: self._read_elevenlabs(view, source),
            OPENROUTER: lambda: self._read_openrouter(view, source, account_id, saved),
        }
        reader = readers.get(source.provider)
        if reader is None:
            view.problem = "not_supported"
            return view
        try:
            await reader()
        except httpx.HTTPStatusError as error:
            rejected = error.response.status_code in (401, 403)
            view.problem = "auth" if rejected else "unreachable"
        except (httpx.HTTPError, ValueError, AttributeError) as error:
            logger.warning("Could not read a balance: %s", type(error).__name__)
            view.problem = "unreachable"
        view.low = any(amount.remaining <= threshold for amount in view.amounts)
        return view

    async def _get(self, url: str, headers: dict[str, str]) -> dict:
        async with httpx.AsyncClient(
            timeout=TIMEOUT_SECONDS, trust_env=False, transport=self._transport
        ) as client:
            response = await client.get(url, headers=headers)
            response.raise_for_status()
            return response.json()

    async def _openrouter(self, path: str, token: str) -> dict:
        body = await self._get(OPENROUTER_API + path, {"Authorization": f"Bearer {token}"})
        return body.get("data") or {}

    async def _read_telnyx(self, view: BalanceView, source: Source) -> None:
        url = "https://api.telnyx.com/v2/balance"
        body = await self._get(url, {"Authorization": f"Bearer {source.token}"})
        data = body.get("data") or {}
        remaining = _number(data.get("available_credit"))
        if remaining is None:
            remaining = _number(data.get("balance"))
        if remaining is None:
            raise ValueError("no balance")
        view.unit = data.get("currency") or "USD"
        view.amounts.append(Amount(kind="account", remaining=remaining))

    async def _read_elevenlabs(self, view: BalanceView, source: Source) -> None:
        data = await self._get(f"{ELEVENLABS_API}/user/subscription", {"xi-api-key": source.token})
        used, limit = _number(data.get("character_count")), _number(data.get("character_limit"))
        if used is None or limit is None:
            raise ValueError("no characters")
        view.amounts.append(Amount(kind="account", remaining=limit - used, total=limit))

    async def _read_openrouter(
        self, view: BalanceView, source: Source, account_id: str, saved
    ) -> None:
        view.can_set_virtual = view.can_add_management_key = True
        management = self._management_key(account_id)
        view.management_key = management is not None
        key = await self._openrouter("/key", source.token)
        used = _number(key.get("usage"))
        if used is not None:
            view.spending = Spending(
                day=_number(key.get("usage_daily")),
                month=_number(key.get("usage_monthly")),
                total=used,
            )
        if management is not None:
            try:
                credits = await self._openrouter("/credits", management)
                bought = _number(credits.get("total_credits"))
                spent = _number(credits.get("total_usage"))
                if bought is None or spent is None:
                    raise ValueError("no credit fields")
                view.amounts.append(Amount(kind="account", remaining=bought - spent, total=bought))
            except (httpx.HTTPError, ValueError, AttributeError) as error:
                # The rest is still worth showing.
                response = getattr(error, "response", None)
                rejected = response is not None and response.status_code in (401, 403)
                view.problem = "management_key" if rejected else "unreachable"
        if saved and saved["virtual_amount"] is not None:
            if saved["virtual_key"] != source.fingerprint or used is None:
                view.virtual_outdated = True
            else:
                view.amounts.append(
                    Amount(
                        kind="virtual",
                        remaining=saved["virtual_amount"] - (used - saved["virtual_usage"]),
                        total=saved["virtual_amount"],
                        since=saved["virtual_at"],
                    )
                )
        left = _number(key.get("limit_remaining"))
        if left is not None:
            view.amounts.append(
                Amount(kind="key_limit", remaining=left, total=_number(key.get("limit")))
            )
