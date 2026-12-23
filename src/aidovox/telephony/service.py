from __future__ import annotations

import asyncio
import json
import os
import secrets
import time
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile

from ..storage.database import Database
from ..storage.filesystem import ensure_private_directory, ensure_private_file
from .ami import AmiClient, AmiError, DtmfError
from .contracts import RegistrationView, SipProfileView, SipProfileWrite
from .pjsip import GenericSipProfile, render_pjsip, render_pjsip_secrets, write_pjsip_configs
from .telnyx import TelnyxClient, TelnyxError, TelnyxPlan, TelnyxReport


def _timestamp() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class TelephonyService:
    """Generic SIP profile, isolated PJSIP config generation and registration diagnostics."""

    def __init__(
        self,
        database: Database,
        secret_dir: Path,
        config_dir: Path,
        ami_host: str = "127.0.0.1",
        ami_port: int = 5038,
        clock: Callable[[], float] = time.time,
    ):
        self.db = database
        self.secret_dir = secret_dir
        self.config_dir = config_dir
        self.ami_host = ami_host
        self.ami_port = ami_port
        self.clock = clock
        self.managed_dir: Path | None = None

    def configure_managed_asterisk(self, directory: Path) -> None:
        ensure_private_directory(directory)
        self.managed_dir = directory
        username = self._read_secret("asterisk-ami-username") or "aidovox"
        password = self._read_secret("asterisk-ami-secret") or secrets.token_hex(24)
        self._write_private(self.secret_dir / "asterisk-ami-username", username)
        self._write_private(self.secret_dir / "asterisk-ami-secret", password)
        self._write_private(
            directory / "manager.conf",
            "[general]\nenabled=yes\nwebenabled=no\nport=5038\nbindaddr=0.0.0.0\n"
            f"displayconnects=no\n[{username}]\nsecret={password}\nread=all\nwrite=all\n",
        )
        account = self.db.connection.execute(
            "SELECT account_id FROM sip_profiles ORDER BY updated_at DESC LIMIT 1"
        ).fetchone()
        if account:
            profile = self.get_profile(account["account_id"])
            self._generate_configs(
                account["account_id"],
                SipProfileWrite.model_validate(
                    profile.model_dump(include=set(SipProfileWrite.model_fields))
                ),
            )

    @staticmethod
    def _write_private(path: Path, content: str) -> None:
        with NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False) as file:
            file.write(content)
        os.replace(file.name, path)

    def get_profile(self, account_id: str) -> SipProfileView:
        row = self.db.connection.execute(
            "SELECT * FROM sip_profiles WHERE account_id = ?", (account_id,)
        ).fetchone()
        if row is None:
            return SipProfileView()
        return SipProfileView(
            name=row["name"],
            host=row["host"],
            port=row["port"],
            username=row["username"],
            caller_id=row["caller_id"],
            transport=row["transport"],
            codecs=json.loads(row["codecs"]),
            credential_configured=bool(row["credential_ref"]),
            active=bool(row["active"]),
        )

    def _remember_line(self, account_id: str, payload: SipProfileWrite) -> str:
        # A saved route is immutable. A change of destination must never inherit a password.
        profile = payload.model_dump_json(exclude={"password"})
        row = self.db.connection.execute(
            "SELECT id FROM phone_lines WHERE account_id=? AND profile=?", (account_id, profile)
        ).fetchone()
        key = row["id"] if row else uuid.uuid4().hex
        if payload.password:
            self._store_password(key, payload.password)
        if not row:
            with self.db.transaction() as connection:
                connection.execute(
                    "INSERT INTO phone_lines(id,account_id,profile,is_default) "
                    "VALUES(?,?,?,NOT EXISTS(SELECT 1 FROM phone_lines WHERE account_id=?))",
                    (key, account_id, profile, account_id),
                )
        return key

    def lines(self, account_id: str) -> list[dict]:
        current = self.db.connection.execute(
            "SELECT line_id FROM sip_profiles WHERE account_id=?", (account_id,)
        ).fetchone()
        if current and not current["line_id"]:
            old = self.get_profile(account_id)
            value = SipProfileWrite.model_validate(
                old.model_dump(include=set(SipProfileWrite.model_fields))
            )
            value.password = self._read_password(account_id)
            key = self._remember_line(account_id, value)
            with self.db.transaction() as connection:
                connection.execute(
                    "UPDATE sip_profiles SET line_id=? WHERE account_id=?", (key, account_id)
                )
            return self.lines(account_id)
        return [
            {
                "id": row["id"],
                **json.loads(row["profile"]),
                "default": bool(row["is_default"]),
                "active": bool(current and current["line_id"] == row["id"]),
                "configured": (
                    self.secret_dir / "telephony" / f"{row['id']}.sip.password"
                ).is_file(),
            }
            for row in self.db.connection.execute(
                "SELECT * FROM phone_lines WHERE account_id=? ORDER BY is_default DESC,rowid",
                (account_id,),
            )
        ]

    def activate(self, account_id: str, line_id: str, *, make_default: bool = False) -> bool:
        line = next(
            (
                x
                for x in self.lines(account_id)
                if x["id"] == line_id or (line_id == "default" and x["default"])
            ),
            None,
        )
        if not line or not line["configured"]:
            return False
        if not line["active"]:
            payload = SipProfileWrite.model_validate(
                {k: v for k, v in line.items() if k in SipProfileWrite.model_fields}
            )
            self._apply(account_id, payload, line["id"])
        if make_default:
            with self.db.transaction() as connection:
                connection.execute(
                    "UPDATE phone_lines SET is_default=(id=?) WHERE account_id=?",
                    (line["id"], account_id),
                )
        return True

    def save_profile(self, account_id: str, payload: SipProfileWrite) -> SipProfileView:
        self.lines(account_id)
        key = self._remember_line(account_id, payload)
        return self._apply(account_id, payload, key)

    def _apply(self, account_id: str, payload: SipProfileWrite, key: str) -> SipProfileView:
        now = _timestamp()
        secret = self._read_password(key)
        credential_ref = self._store_password(account_id, secret) if secret else None
        with self.db.transaction() as connection:
            connection.execute(
                """INSERT INTO sip_profiles
                (account_id, name, host, port, username, caller_id, transport, codecs,
                 credential_ref, active, created_at, updated_at,line_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?)
                ON CONFLICT(account_id) DO UPDATE SET
                    name = excluded.name, host = excluded.host, port = excluded.port,
                    username = excluded.username, caller_id = excluded.caller_id,
                    transport = excluded.transport, codecs = excluded.codecs,
                    credential_ref = excluded.credential_ref, updated_at =
                        excluded.updated_at,line_id=excluded.line_id""",
                (
                    account_id,
                    payload.name,
                    payload.host,
                    payload.port,
                    payload.username,
                    payload.caller_id,
                    payload.transport,
                    json.dumps(payload.codecs),
                    credential_ref,
                    now,
                    now,
                    key,
                ),
            )
        if credential_ref:
            self._generate_configs(account_id, payload)
        else:
            self._clear_config(account_id)
        return self.get_profile(account_id)

    def delete_profile(self, account_id: str) -> None:
        key = self.db.connection.execute(
            "SELECT line_id FROM sip_profiles WHERE account_id=?", (account_id,)
        ).fetchone()
        with self.db.transaction() as connection:
            connection.execute("DELETE FROM sip_profiles WHERE account_id = ?", (account_id,))
            if key and key["line_id"]:
                connection.execute(
                    "DELETE FROM phone_lines WHERE account_id=? AND id=?",
                    (account_id, key["line_id"]),
                )
                connection.execute(
                    "UPDATE phone_lines SET is_default=1 WHERE id=(SELECT id FROM "
                    "phone_lines WHERE account_id=? ORDER BY is_default DESC,rowid LIMIT 1)",
                    (account_id,),
                )
                (self.secret_dir / "telephony" / f"{key['line_id']}.sip.password").unlink(
                    missing_ok=True
                )
        self._clear_config(account_id)

    def _clear_config(self, account_id: str) -> None:
        (self.secret_dir / "telephony" / f"{account_id}.sip.password").unlink(missing_ok=True)
        for name in ("pjsip.conf", "pjsip_secrets.conf"):
            (self.config_dir / account_id / name).unlink(missing_ok=True)

        if self.managed_dir is not None:
            (self.managed_dir / "pjsip.conf").unlink(missing_ok=True)

    @property
    def telnyx_token_path(self) -> Path:
        return self.secret_dir / "telnyx-api-key"

    def telnyx_configured(self) -> bool:
        return self.telnyx_token() is not None

    def telnyx_token(self) -> str | None:
        return self._read_secret("telnyx-api-key")

    def save_telnyx_token(self, token: str) -> None:
        ensure_private_directory(self.secret_dir)
        path = self.telnyx_token_path
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            os.write(descriptor, token.encode())
        finally:
            os.close(descriptor)
        ensure_private_file(path)

    def clear_telnyx_token(self) -> None:
        self.telnyx_token_path.unlink(missing_ok=True)

    async def telnyx_report(self) -> TelnyxReport:
        token = self._read_secret("telnyx-api-key")
        if not token:
            return TelnyxReport(configured=False, ready=False, checks=[])
        return await TelnyxClient(token).audit()

    def _telnyx(self, token: str) -> TelnyxClient:
        installation = self._read_secret("telnyx-installation")
        if not installation:
            installation = uuid.uuid4().hex
            self._write_private(self.secret_dir / "telnyx-installation", installation)
        return TelnyxClient(token, installation=installation)

    async def telnyx_plan(self, number=None, profile=None) -> TelnyxPlan:
        token = self._read_secret("telnyx-api-key")
        if not token:
            raise TelnyxError("Сначала сохраните API key Telnyx")
        return await self._telnyx(token).plan(number, profile)

    async def telnyx_provision(self, account_id: str, number=None, profile=None) -> SipProfileView:
        token = self._read_secret("telnyx-api-key")
        if not token:
            raise TelnyxError("Сначала сохраните API key Telnyx")
        credentials = await self._telnyx(token).apply(number, profile)
        return self.save_profile(
            account_id,
            SipProfileWrite(
                name="Telnyx",
                host=credentials.host,
                port=credentials.port,
                username=credentials.username,
                caller_id=credentials.caller_id,
                transport="udp",
                codecs=["alaw", "ulaw"],
                password=credentials.password,
            ),
        )

    async def registration_status(self, account_id: str) -> RegistrationView:
        username = self._read_secret("asterisk-ami-username")
        secret = self._read_secret("asterisk-ami-secret")
        if not username or not secret:
            return RegistrationView(state="not_configured", reason="ami_not_configured")
        client = AmiClient(self.ami_host, self.ami_port, username, secret)
        try:
            output = "\n".join(await client.command("pjsip show registrations"))
        except AmiError as error:
            return RegistrationView(state="unreachable", reason=str(error))
        if "No objects found" in output:
            return RegistrationView(state="not_configured")
        endpoint = self.endpoint(account_id)
        if not endpoint or not any(
            "Registered" in line and line.strip().startswith(endpoint + "-registration/")
            for line in output.splitlines()
        ):
            return RegistrationView(state="unregistered")
        if self.managed_dir is None:
            # An independently managed Asterisk may still be using an older line
            # with the same endpoint name. Verify its loaded identity before dialing.
            profile = self.get_profile(account_id)
            try:
                registration = await client.command(
                    "pjsip show registration " + endpoint + "-registration"
                )
                details = await client.command("pjsip show endpoint " + endpoint)
            except (AmiError, OSError) as exc:
                return RegistrationView(state="unreachable", reason=str(exc))

            def value(lines, key):
                for line in "\n".join(lines).splitlines():
                    label, _, field = line.partition(":")
                    if label.strip() == key:
                        return field.strip()
                return ""

            uri = f"sip:{profile.username}@{profile.host}"
            if (
                value(registration, "client_uri") not in {uri, f"{uri}:{profile.port}"}
                or value(details, "from_user") != profile.caller_id
            ):
                return RegistrationView(state="unregistered", reason="line_mismatch")
        return RegistrationView(state="registered")

    def _ami(self) -> AmiClient:
        username = self._read_secret("asterisk-ami-username")
        secret = self._read_secret("asterisk-ami-secret")
        if not username or not secret:
            raise AmiError("ami_not_configured")
        return AmiClient(self.ami_host, self.ami_port, username, secret)

    async def originate(self, channel: str, application: str, data: str | None = None) -> dict:
        fields = {"Channel": channel, "Application": application}
        if data:
            fields["Data"] = data
        response = await self._ami().action("Originate", **fields)
        return {"status": response.get("Response", "unknown")}

    async def hangup(self, channel: str) -> dict:
        response = await self._ami().action("Hangup", Channel=channel)
        return {"status": response.get("Response", "unknown")}

    async def play_dtmf(self, channel: str, digit: str, duration_ms: int = 250) -> dict:
        response = await self._ami().action(
            "PlayDTMF", Channel=channel, Digit=digit, Duration=str(duration_ms)
        )
        return {"status": response.get("Response", "unknown")}

    async def send_dtmf(self, channel: str, keys: str, gap: float = 0.15) -> None:
        """Press keys one by one; ``channel`` may be the call's channel id."""
        for index, digit in enumerate(keys):
            try:
                status = (await self.play_dtmf(channel, digit))["status"]
            except (AmiError, OSError, TimeoutError) as error:
                # Sent but unanswered: the digit may have played.
                raise DtmfError(keys[:index], uncertain=True) from error
            if status != "Success":
                raise DtmfError(keys[:index])
            await asyncio.sleep(gap)

    def endpoint(self, account_id: str) -> str:
        # Only the managed PBX can acknowledge an exact line after a config reload.
        if self.managed_dir is None:
            return self.get_profile(account_id).name or ""
        row = self.db.connection.execute(
            "SELECT line_id FROM sip_profiles WHERE account_id=?", (account_id,)
        ).fetchone()
        return (
            "av" + row["line_id"][:12]
            if row and row["line_id"]
            else self.get_profile(account_id).name or ""
        )

    def _generate_configs(self, account_id: str, payload: SipProfileWrite) -> None:
        password = self._read_password(account_id)
        if not password:
            return
        profile = GenericSipProfile(
            name=payload.name,
            host=payload.host,
            port=payload.port,
            username=payload.username,
            caller_id=payload.caller_id,
            transport=payload.transport,
            codecs=payload.codecs,
        )
        write_pjsip_configs(self.config_dir / account_id, profile, password)
        if self.managed_dir is not None:
            profile = profile.model_copy(update={"name": self.endpoint(account_id)})
            config = render_pjsip(profile).split("\n", 1)[1]
            self._write_private(
                self.managed_dir / "pjsip.conf",
                config + "\n" + render_pjsip_secrets(profile, password),
            )

    def _store_password(self, account_id: str, password: str) -> str:
        reference = f"{account_id}.sip.password"
        directory = self.secret_dir / "telephony"
        ensure_private_directory(directory)
        path = directory / reference
        temporary = directory / f".{reference}.tmp"
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            os.write(descriptor, password.encode())
        finally:
            os.close(descriptor)
        os.replace(temporary, path)
        ensure_private_file(path)
        return reference

    def _read_password(self, account_id: str) -> str | None:
        path = self.secret_dir / "telephony" / f"{account_id}.sip.password"
        return path.read_text(encoding="utf-8").strip() if path.is_file() else None

    def _read_secret(self, name: str) -> str | None:
        path = self.secret_dir / name
        return path.read_text(encoding="utf-8").strip() if path.is_file() else None
