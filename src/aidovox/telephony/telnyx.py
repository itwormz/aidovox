"""Read-only Telnyx checks and explicit SIP provisioning per installation and number."""

from __future__ import annotations

import secrets
import uuid
from typing import Literal

import httpx

from ..tasks.schema import StrictModel

TELNYX_BASE_URL = "https://api.telnyx.com/v2"
TIMEOUT_SECONDS = 30.0
SIP_HOST = "sip.telnyx.com"

TOKEN = "Доступ к API"
BALANCE = "Баланс"
NUMBERS = "Номера и Caller ID"
PROFILES = "Исходящие профили"
CONNECTIONS = "SIP-подключение"
KYC = "Проверка требований (KYC)"
FAILED_REQUEST = "Запрос не выполнен"


class TelnyxError(Exception):
    """A safe, user-facing provisioning problem (no secrets, no upstream body)."""


class TelnyxCheck(StrictModel):
    id: str
    label: str
    status: Literal["ok", "warn", "fail", "unknown"]
    detail: str | None = None
    hint: str | None = None


class TelnyxReport(StrictModel):
    configured: bool
    ready: bool
    checks: list[TelnyxCheck]
    account: dict[str, object] | None = None


class TelnyxPlan(StrictModel):
    ready: bool
    blockers: list[str] = []
    connection_name: str
    connection_exists: bool = False
    username: str | None = None
    caller_id: str | None = None
    outbound_profile_id: str | None = None
    host: str = SIP_HOST
    port: int = 5060
    actions: list[str] = []
    numbers: list[str] = []
    profiles: dict[str, str] = {}


class TelnyxSipCredentials(StrictModel):
    host: str
    port: int
    username: str
    caller_id: str
    password: str


def _check(
    check_id: str,
    label: str,
    status: Literal["ok", "warn", "fail", "unknown"],
    detail: str | None = None,
    hint: str | None = None,
) -> TelnyxCheck:
    return TelnyxCheck(id=check_id, label=label, status=status, detail=detail, hint=hint)


def _amount(value: object) -> float | None:
    try:
        return float(str(value))
    except (TypeError, ValueError):
        return None


class TelnyxClient:
    """Only apply() changes provider resources."""

    def __init__(
        self,
        token: str,
        base_url: str = TELNYX_BASE_URL,
        timeout: float = TIMEOUT_SECONDS,
        installation: str | None = None,
    ) -> None:
        self.token = token
        self.base_url = base_url
        self.timeout = timeout
        self.installation = installation or uuid.uuid4().hex

    async def _get(self, client: httpx.AsyncClient, path: str) -> httpx.Response:
        return await client.get(
            path,
            headers={"Authorization": f"Bearer {self.token}"},
            params={"page[size]": 50},
        )

    async def _pages(self, client, path, *, optional=False):
        items = []
        page = 1
        while True:
            response = await client.get(
                path,
                headers={"Authorization": f"Bearer {self.token}"},
                params={"page[size]": 50, "page[number]": page},
            )
            if optional and response.status_code in {403, 404}:
                return []
            if response.status_code != 200:
                raise TelnyxError(f"Telnyx {path} (HTTP {response.status_code})")
            body = response.json()
            items.extend(body.get("data", []))
            if page >= (body.get("meta", {}).get("total_pages") or 1):
                return items
            page += 1

    async def _numbers_available(self, client):
        verified = await self._pages(client, "/verified_numbers", optional=True)
        owned = await self._pages(client, "/phone_numbers", optional=True)
        values = [i for i in verified if i.get("status") in (None, "verified", "approved")]
        values.extend(i for i in owned if i.get("status") == "active")
        return list({i["phone_number"]: i for i in values if i.get("phone_number")}.values())

    async def _collect(self, client: httpx.AsyncClient) -> tuple[list, list, list]:
        numbers = await self._numbers_available(client)
        profiles = await self._pages(client, "/outbound_voice_profiles")
        connections = await self._pages(client, "/credential_connections")
        return numbers, [p for p in profiles if p.get("enabled", True)], connections

    def _identity(self, number):
        suffix = uuid.uuid5(uuid.NAMESPACE_URL, f"{self.installation}/{number}").hex[:14]
        return "aidovox-" + suffix, "av" + suffix

    async def plan(self, number: str | None = None, profile: str | None = None) -> TelnyxPlan:
        """Describe the SIP provisioning changes without mutating Telnyx."""
        async with httpx.AsyncClient(
            base_url=self.base_url, timeout=self.timeout, trust_env=False
        ) as client:
            verified, profiles, connections = await self._collect(client)
        blockers: list[str] = []
        if not verified:
            blockers.append("Нет активного или подтверждённого номера для Caller ID")
        if not profiles:
            blockers.append("Нет активного исходящего профиля")
        if blockers:
            return TelnyxPlan(
                ready=False,
                blockers=blockers,
                connection_name=self._identity(number)[0],
            )
        numbers = [item["phone_number"] for item in verified]
        options = {item["id"]: item.get("name") or item["id"] for item in profiles}
        ani = number if number is not None else numbers[0]
        profile_id = profile if profile is not None else next(iter(options))
        if ani not in numbers or profile_id not in options:
            raise TelnyxError("Выбранный номер или исходящий профиль недоступен")
        name, username = self._identity(ani)
        existing = next((c for c in connections if c.get("connection_name") == name), None)
        if existing and existing.get("user_name") != username:
            raise TelnyxError("Имя SIP-подключения уже занято")
        actions = [
            f"{'Обновить' if existing else 'Создать'} подключение {name}",
            f"Сменить пароль SIP для пользователя {username}",
            f"Привязать исходящий профиль {profile_id}",
            f"Caller ID = {ani}, лимит каналов 1",
            f"Прописать SIP-профиль приложения: {SIP_HOST}:5060 (udp)",
        ]
        return TelnyxPlan(
            ready=True,
            connection_name=name,
            connection_exists=bool(existing),
            username=username,
            caller_id=ani,
            outbound_profile_id=profile_id,
            actions=actions,
            numbers=numbers,
            profiles=options,
        )

    async def apply(
        self, number: str | None = None, profile: str | None = None
    ) -> TelnyxSipCredentials:
        """Rotate the SIP password and return app-side SIP credentials."""
        async with httpx.AsyncClient(
            base_url=self.base_url, timeout=self.timeout, trust_env=False
        ) as client:
            verified, profiles, connections = await self._collect(client)
            if not verified or not profiles:
                raise TelnyxError("Нужны подтверждённый номер и исходящий voice-профиль")
            numbers = [item["phone_number"] for item in verified]
            profile_ids = [item["id"] for item in profiles]
            ani = number if number is not None else numbers[0]
            profile_id = profile if profile is not None else profile_ids[0]
            if ani not in numbers or profile_id not in profile_ids:
                raise TelnyxError("Выбранный номер или исходящий профиль недоступен")
            name, username = self._identity(ani)
            existing = next((c for c in connections if c.get("connection_name") == name), None)
            if existing and existing.get("user_name") != username:
                raise TelnyxError("Имя SIP-подключения уже занято")
            password = secrets.token_urlsafe(24)
            outbound = {
                "outbound_voice_profile_id": profile_id,
                "ani_override": ani,
                "ani_override_type": "always",
                "channel_limit": 1,
            }
            headers = {"Authorization": f"Bearer {self.token}"}
            if existing:
                response = await client.patch(
                    f"/credential_connections/{existing['id']}",
                    headers=headers,
                    json={"password": password, "outbound": outbound, "active": True},
                )
            else:
                response = await client.post(
                    "/credential_connections",
                    headers=headers,
                    json={
                        "connection_name": name,
                        "active": True,
                        "user_name": username,
                        "password": password,
                        "anchorsite_override": "Latency",
                        "sip_uri_calling_preference": "disabled",
                        "dtmf_type": "RFC 2833",
                        "outbound": outbound,
                    },
                )
            if response.status_code not in (200, 201):
                raise TelnyxError(
                    f"Telnyx отклонил изменение подключения (HTTP {response.status_code})"
                )
        return TelnyxSipCredentials(
            host=SIP_HOST, port=5060, username=username, caller_id=ani, password=password
        )

    async def audit(self) -> TelnyxReport:
        checks: list[TelnyxCheck] = []
        async with httpx.AsyncClient(
            base_url=self.base_url, timeout=self.timeout, trust_env=False
        ) as client:
            try:
                balance = await self._get(client, "/balance")
            except httpx.HTTPError:
                return self._aborted("Telnyx недоступен", "Проверьте сеть и повторите")
            if balance.status_code in (401, 403):
                return self._aborted("Токен отклонён", "Проверьте API key")
            if balance.status_code != 200:
                return self._aborted(f"HTTP {balance.status_code}")
            checks.append(_check("token", TOKEN, "ok", "Токен принят"))

            data = balance.json().get("data", {})
            currency = data.get("currency") or ""
            account = {
                "balance": data.get("balance"),
                "available_credit": data.get("available_credit"),
                "credit_limit": data.get("credit_limit"),
                "currency": currency,
            }
            checks.append(self._balance(data, currency))
            checks.append(await self._numbers(client))
            checks.append(await self._profiles(client))
            checks.append(await self._connections(client))
            checks.append(await self._requirements(client))
        ready = all(check.status == "ok" for check in checks)
        return TelnyxReport(configured=True, ready=ready, checks=checks, account=account)

    @staticmethod
    def _aborted(detail: str, hint: str | None = None) -> TelnyxReport:
        return TelnyxReport(
            configured=True,
            ready=False,
            checks=[_check("token", TOKEN, "fail", detail, hint)],
        )

    @staticmethod
    def _balance(data: dict, currency: str) -> TelnyxCheck:
        amount = _amount(data.get("available_credit"))
        if amount is None:
            amount = _amount(data.get("balance"))
        shown = f"{amount:g} {currency}".strip() if amount is not None else currency
        if amount is None:
            return _check("balance", BALANCE, "unknown", "Не удалось прочитать")
        if amount > 0:
            return _check("balance", BALANCE, "ok", shown)
        return _check("balance", BALANCE, "fail", shown or "0", "Пополните баланс Telnyx")

    async def _numbers(self, client: httpx.AsyncClient) -> TelnyxCheck:
        try:
            verified = await self._numbers_available(client)
        except (httpx.HTTPError, TelnyxError):
            return _check("numbers", NUMBERS, "unknown", FAILED_REQUEST)
        if verified:
            return _check("numbers", NUMBERS, "ok", f"{len(verified)} доступных номер(а)")
        return _check(
            "numbers",
            NUMBERS,
            "fail",
            "Нет доступных номеров",
            "Подтвердите номер в Telnyx для Caller ID",
        )

    async def _profiles(self, client: httpx.AsyncClient) -> TelnyxCheck:
        try:
            response = await self._get(client, "/outbound_voice_profiles")
        except httpx.HTTPError:
            return _check("profiles", PROFILES, "unknown", FAILED_REQUEST)
        if response.status_code != 200:
            return _check("profiles", PROFILES, "unknown", f"HTTP {response.status_code}")
        enabled = [item for item in response.json().get("data", []) if item.get("enabled", True)]
        if enabled:
            return _check("profiles", PROFILES, "ok", f"{len(enabled)} активных профилей")
        return _check(
            "profiles",
            PROFILES,
            "fail",
            "Нет активного исходящего профиля",
            "Создайте Outbound Voice Profile в Telnyx",
        )

    async def _connections(self, client: httpx.AsyncClient) -> TelnyxCheck:
        try:
            response = await self._get(client, "/connections")
        except httpx.HTTPError:
            return _check("connections", CONNECTIONS, "unknown", FAILED_REQUEST)
        if response.status_code != 200:
            return _check("connections", CONNECTIONS, "unknown", f"HTTP {response.status_code}")
        usable = [
            item
            for item in response.json().get("data", [])
            if item.get("active", True) and item.get("outbound_voice_profile_id")
        ]
        if usable:
            names = ", ".join(
                str(item.get("connection_name") or item.get("id")) for item in usable[:3]
            )
            return _check("connections", CONNECTIONS, "ok", names)
        return _check(
            "connections",
            CONNECTIONS,
            "fail",
            "Нет активного подключения с voice-профилем",
            "Провижининг SIP создаст подключение",
        )

    async def _requirements(self, client: httpx.AsyncClient) -> TelnyxCheck:
        try:
            response = await self._get(client, "/requirement_groups")
        except httpx.HTTPError:
            return _check("kyc", KYC, "unknown", FAILED_REQUEST)
        if response.status_code == 404:
            return _check("kyc", KYC, "ok", "Требований нет")
        if response.status_code != 200:
            return _check("kyc", KYC, "unknown", f"HTTP {response.status_code}")
        groups = response.json().get("data", [])
        if not groups:
            return _check("kyc", KYC, "ok", "Требований нет")
        declined = [item for item in groups if item.get("status") == "declined"]
        pending = [
            item for item in groups if item.get("status") in ("pending-approval", "unapproved")
        ]
        if declined:
            return _check(
                "kyc",
                KYC,
                "fail",
                f"{len(declined)} отклонено",
                "Проверьте Regulatory Requirements в Telnyx",
            )
        if pending:
            return _check("kyc", KYC, "warn", f"{len(pending)} на рассмотрении")
        return _check("kyc", KYC, "ok", f"{len(groups)} согласовано")
