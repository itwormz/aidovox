from __future__ import annotations

import asyncio
from contextlib import suppress


class AmiError(RuntimeError):
    pass


class DtmfError(AmiError):
    """Keypad tones stopped part-way; ``sent`` holds the digits that went through.

    ``uncertain``: the next digit got no answer (timeout or lost link) and may have played;
    otherwise the PBX rejected it and it did not.
    """

    def __init__(self, sent: str, *, uncertain: bool = False):
        super().__init__("dtmf_unknown" if uncertain else "dtmf_rejected")
        self.sent = sent
        self.uncertain = uncertain


async def _read_message(reader: asyncio.StreamReader, timeout: float) -> dict[str, str]:
    fields: dict[str, str] = {}
    while True:
        line = await asyncio.wait_for(reader.readline(), timeout)
        if line in (b"", b"\r\n", b"\n"):
            return fields
        key, separator, value = line.decode("utf-8", errors="replace").rstrip("\r\n").partition(":")
        if separator:
            cleaned = value.lstrip()
            fields[key] = f"{fields[key]}\n{cleaned}" if key in fields else cleaned


class AmiClient:
    """Minimal Asterisk Manager Interface client. Secrets are never logged."""

    def __init__(
        self,
        host: str,
        port: int,
        username: str,
        secret: str,
        timeout: float = 5.0,
    ):
        self.host = host
        self.port = port
        self.username = username
        self.secret = secret
        self.timeout = timeout

    async def _send(self, writer: asyncio.StreamWriter, **fields: str) -> None:
        if any("\n" in v or "\r" in v for v in fields.values()):
            raise AmiError("invalid_field")
        payload = "".join(f"{key}: {value}\r\n" for key, value in fields.items())
        writer.write((payload + "\r\n").encode("utf-8"))
        await writer.drain()

    async def action(self, action: str, **fields: str) -> dict[str, str]:
        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(self.host, self.port), self.timeout
            )
        except (OSError, TimeoutError) as error:
            raise AmiError("unreachable") from error
        try:
            banner = await asyncio.wait_for(reader.readline(), self.timeout)
            if not banner.startswith(b"Asterisk Call Manager/"):
                raise AmiError("bad_banner")
            await self._send(
                writer, Action="Login", Username=self.username, Secret=self.secret, Events="off"
            )
            login = await _read_message(reader, self.timeout)
            if login.get("Response") != "Success":
                raise AmiError("login_failed")
            await self._send(writer, Action=action, ActionID="aidovox", **fields)
            response = await _read_message(reader, self.timeout)
            if response.get("Response") == "Error":
                raise AmiError(response.get("Message", "error"))
            return response
        except TimeoutError as error:
            raise AmiError("timeout") from error
        finally:
            with suppress(OSError):
                await self._send(writer, Action="Logoff")
            writer.close()
            with suppress(OSError):
                await writer.wait_closed()

    async def command(self, text: str) -> list[str]:
        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(self.host, self.port), self.timeout
            )
        except (OSError, TimeoutError) as error:
            raise AmiError("unreachable") from error
        try:
            banner = await asyncio.wait_for(reader.readline(), self.timeout)
            if not banner.startswith(b"Asterisk Call Manager/"):
                raise AmiError("bad_banner")
            await self._send(
                writer, Action="Login", Username=self.username, Secret=self.secret, Events="off"
            )
            login = await _read_message(reader, self.timeout)
            if login.get("Response") != "Success":
                raise AmiError("login_failed")
            await self._send(writer, Action="Command", Command=text, ActionID="aidovox")
            outputs: list[str] = []
            while True:
                message = await _read_message(reader, self.timeout)
                if not message:
                    if reader.at_eof():
                        raise AmiError("disconnected")
                    continue
                if message.get("Response") == "Error":
                    raise AmiError(message.get("Message", "error"))
                if "Output" in message:
                    outputs.append(message["Output"])
                # Asterisk >=16 returns the whole Command output in one message;
                # older servers stream Output lines until --END COMMAND--.
                if message.get("Response") in ("Success", "Follows"):
                    break
            return outputs
        except TimeoutError as error:
            raise AmiError("timeout") from error
        finally:
            with suppress(OSError):
                await self._send(writer, Action="Logoff")
            writer.close()
            with suppress(OSError):
                await writer.wait_closed()
