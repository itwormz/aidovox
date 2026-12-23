from __future__ import annotations

import hashlib
import ipaddress
import json
import math
import os
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

from ..storage.database import Database
from ..storage.filesystem import ensure_private_directory, ensure_private_file
from .adapters import build_adapter
from .contracts import (
    Capability,
    Component,
    ComponentProfileView,
    ComponentProfileWrite,
    ComponentStatus,
    Health,
    LatencyMetric,
    ProbeResult,
    StatusContext,
    StatusReport,
    VoiceError,
)

COMPONENTS: tuple[Component, ...] = ("stt", "llm", "tts")
SECRET_HEADERS = frozenset({"authorization", "cookie", "proxy-authorization"})
TARGETS: dict[str, float | None] = {
    "stt_final": 400.0,
    "llm_first_token": 800.0,
    "llm_total": 3000.0,
    "tts_first_audio": 600.0,
    "tts_total": 2500.0,
    "turn": None,
}
WINDOW_SECONDS = {"recent_5m": 300.0, "recent_1h": 3600.0}


def _timestamp() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _validate_source(source_kind: str, base_url: str | None) -> None:
    if source_kind == "local_worker":
        if base_url:
            raise VoiceError("local_worker_must_not_have_url")
        return
    if not base_url:
        raise VoiceError("base_url_required")
    parsed = urlsplit(base_url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username:
        raise VoiceError("invalid_base_url")
    if source_kind == "local_endpoint":
        try:
            loopback = ipaddress.ip_address(parsed.hostname).is_loopback
        except ValueError:
            loopback = parsed.hostname == "localhost"
        if parsed.scheme != "http" or not loopback:
            raise VoiceError("local_endpoint_must_be_loopback_http")


def _validate_headers(headers: dict[str, str]) -> None:
    for name, value in headers.items():
        if name.strip().casefold() in SECRET_HEADERS:
            raise VoiceError("secret_header_not_allowed")
        if any(character in value for character in ("\r", "\n")):
            raise VoiceError("invalid_header_value")


class VoiceService:
    """Persisted STT/LLM/TTS profile source contract and safe capability/health status."""

    def __init__(
        self,
        database: Database,
        secret_dir: Path,
        clock: Callable[[], float] = time.time,
    ):
        self.db = database
        self.secret_dir = secret_dir
        self.clock = clock

    def list_profiles(self, account_id: str) -> list[ComponentProfileView]:
        rows = {
            row["component"]: row
            for row in self.db.connection.execute(
                "SELECT * FROM voice_component_profiles WHERE account_id = ?", (account_id,)
            )
        }
        return [self._view(account_id, component, rows.get(component)) for component in COMPONENTS]

    def save_profile(
        self, account_id: str, component: Component, payload: ComponentProfileWrite
    ) -> ComponentProfileView:
        _validate_source(payload.source_kind, payload.base_url)
        _validate_headers(payload.headers)
        now = _timestamp()
        with self.db.transaction() as connection:
            existing = connection.execute(
                "SELECT credential_ref, credential_hint FROM voice_component_profiles "
                "WHERE account_id = ? AND component = ?",
                (account_id, component),
            ).fetchone()
            credential_ref = existing["credential_ref"] if existing else None
            hint = existing["credential_hint"] if existing else None
            if payload.token:
                credential_ref, hint = self._store_token(account_id, component, payload.token)
            if not credential_ref and payload.source_kind == "external_endpoint":
                raise VoiceError("credential_required_for_external_endpoint")
            connection.execute(
                """INSERT INTO voice_component_profiles
                (account_id, component, source_kind, adapter, model_id, base_url, timeout_seconds,
                 headers, voice, credential_ref, credential_hint, state, active, capability,
                 health, latency, tested_at, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'saved_untested', 0,
                        NULL, NULL, NULL, NULL, ?, ?)
                ON CONFLICT(account_id, component) DO UPDATE SET
                    source_kind = excluded.source_kind,
                    adapter = excluded.adapter,
                    model_id = excluded.model_id,
                    base_url = excluded.base_url,
                    timeout_seconds = excluded.timeout_seconds,
                    headers = excluded.headers,
                    voice = excluded.voice,
                    credential_ref = excluded.credential_ref,
                    credential_hint = excluded.credential_hint,
                    state = 'saved_untested',
                    active = 0,
                    capability = NULL,
                    health = NULL,
                    latency = NULL,
                    tested_at = NULL,
                    updated_at = excluded.updated_at""",
                (
                    account_id,
                    component,
                    payload.source_kind,
                    payload.adapter,
                    payload.model_id,
                    payload.base_url,
                    payload.timeout_seconds,
                    json.dumps(payload.headers, sort_keys=True),
                    payload.voice,
                    credential_ref,
                    hint,
                    now,
                    now,
                ),
            )
        return self.get_profile(account_id, component)

    def get_profile(self, account_id: str, component: Component) -> ComponentProfileView:
        row = self._row(account_id, component)
        return self._view(account_id, component, row)

    def test_profile(self, account_id: str, component: Component) -> ComponentStatus:
        row = self._row(account_id, component)
        if row is None:
            raise VoiceError("profile_not_configured", 404)
        view = self._view(account_id, component, row)
        adapter = build_adapter(component, view, self._read_token(row["credential_ref"]))
        result = (
            adapter.probe()
            if adapter
            else ProbeResult(health=Health(ok=False, code="unsupported_source"))
        )
        return self.record_probe(account_id, component, result)

    def record_probe(
        self, account_id: str, component: Component, result: ProbeResult
    ) -> ComponentStatus:
        now = _timestamp()
        capability, health, latency = result.capability, result.health, result.latency
        state = "tested" if health.ok else "failed"
        with self.db.transaction() as connection:
            connection.execute(
                "UPDATE voice_component_profiles SET state = ?, capability = ?, health = ?, "
                "latency = ?, tested_at = ?, updated_at = ? "
                "WHERE account_id = ? AND component = ?",
                (
                    state,
                    capability.model_dump_json() if capability else None,
                    health.model_dump_json(),
                    json.dumps([metric.model_dump() for metric in latency]),
                    now,
                    now,
                    account_id,
                    component,
                ),
            )
            if health.ok:
                for metric in latency:
                    if metric.current_ms is not None:
                        connection.execute(
                            "INSERT INTO voice_latency_samples"
                            "(account_id, component, metric, value_ms, created_at) "
                            "VALUES (?, ?, ?, ?, ?)",
                            (account_id, component, metric.name, metric.current_ms, self.clock()),
                        )
        return self._status(account_id, component, self._row(account_id, component))

    def activate_profile(self, account_id: str, component: Component) -> ComponentProfileView:
        row = self._row(account_id, component)
        if row is None:
            raise VoiceError("profile_not_configured", 404)
        health = self._health(row)
        if row["state"] != "tested" or health is None or not health.ok:
            raise VoiceError("profile_not_tested")
        with self.db.transaction() as connection:
            connection.execute(
                "UPDATE voice_component_profiles SET state = 'active', active = 1, "
                "updated_at = ? WHERE account_id = ? AND component = ?",
                (_timestamp(), account_id, component),
            )
        return self.get_profile(account_id, component)

    def transcribe(self, account_id: str, audio: bytes, language: str = "") -> str:
        return self._transcribe(account_id, audio, detect_language=False, language=language)[0]

    def transcribe_with_language(self, account_id: str, audio: bytes) -> tuple[str, str | None]:
        return self._transcribe(account_id, audio, detect_language=True)

    def _transcribe(
        self, account_id: str, audio: bytes, *, detect_language: bool, language: str = ""
    ) -> tuple[str, str | None]:
        row = self._row(account_id, "stt")
        if row is None or row["state"] != "active":
            raise VoiceError("stt_not_active")
        view = self._view(account_id, "stt", row)
        adapter = build_adapter("stt", view, self._read_token(row["credential_ref"]))
        if not hasattr(adapter, "transcribe"):
            raise VoiceError("stt_not_active")
        try:
            if detect_language and hasattr(adapter, "transcribe_with_language"):
                return adapter.transcribe_with_language(audio)
            return adapter.transcribe(audio, language=language), None
        except VoiceError:
            raise
        except Exception as error:  # noqa: BLE001 - mapped to a safe code
            raise VoiceError("stt_failed") from error

    def chat(self, account_id: str, messages: list[dict[str, str]]) -> str:
        row = self._row(account_id, "llm")
        if row is None or row["state"] != "active":
            raise VoiceError("llm_not_active")
        view = self._view(account_id, "llm", row)
        adapter = build_adapter("llm", view, self._read_token(row["credential_ref"]))
        if not hasattr(adapter, "chat"):
            raise VoiceError("llm_not_active")
        try:
            return adapter.chat(messages)
        except VoiceError:
            raise
        except Exception as error:  # noqa: BLE001 - mapped to a safe code
            raise VoiceError("llm_failed") from error

    def chat_stream(self, account_id: str, messages: list[dict[str, str]]):
        """Yield the reply as it is written; in one piece if the adapter cannot stream."""
        row = self._row(account_id, "llm")
        if row is None or row["state"] != "active":
            raise VoiceError("llm_not_active")
        view = self._view(account_id, "llm", row)
        adapter = build_adapter("llm", view, self._read_token(row["credential_ref"]))
        if not hasattr(adapter, "chat_stream"):
            yield self.chat(account_id, messages)
            return
        try:
            yield from adapter.chat_stream(messages)
        except VoiceError:
            raise
        except Exception as error:  # noqa: BLE001 - mapped to a safe code
            raise VoiceError("llm_failed") from error

    def synthesize(self, account_id: str, text: str, response_format: str = "mp3") -> bytes:
        row = self._row(account_id, "tts")
        if row is None or row["state"] != "active":
            raise VoiceError("tts_not_active")
        view = self._view(account_id, "tts", row)
        adapter = build_adapter("tts", view, self._read_token(row["credential_ref"]))
        if not hasattr(adapter, "synthesize"):
            raise VoiceError("tts_not_active")
        try:
            return adapter.synthesize(text, response_format)
        except VoiceError:
            raise
        except Exception as error:  # noqa: BLE001 - mapped to a safe code
            raise VoiceError("tts_failed") from error

    def synthesize_stream(self, account_id: str, text: str, response_format: str = "pcm"):
        row = self._row(account_id, "tts")
        if row is None or row["state"] != "active":
            raise VoiceError("tts_not_active")
        view = self._view(account_id, "tts", row)
        adapter = build_adapter("tts", view, self._read_token(row["credential_ref"]))
        if not hasattr(adapter, "synthesize_stream"):
            raise VoiceError("tts_not_active")
        try:
            yield from adapter.synthesize_stream(text, response_format)
        except VoiceError:
            raise
        except Exception as error:  # noqa: BLE001 - mapped to a safe code
            raise VoiceError("tts_failed") from error

    def is_active(self, account_id: str, component: Component) -> bool:
        row = self._row(account_id, component)
        return bool(row and row["state"] == "active")

    def component_state(self, account_id: str, component: Component) -> str:
        row = self._row(account_id, component)
        return row["state"] if row else "missing"

    def is_placeholder(self, account_id: str, component: Component) -> bool:
        row = self._row(account_id, component)
        return bool(row and self._is_placeholder_row(row))

    @staticmethod
    def _is_placeholder_row(row) -> bool:
        return (row["adapter"] or "").lower().startswith("fake") or row["adapter"] == "whisper_stt"

    def source_kind(self, account_id: str, component: Component) -> str | None:
        row = self._row(account_id, component)
        return row["source_kind"] if row else None

    def status(self, account_id: str, context: StatusContext = "synthetic_test") -> StatusReport:
        rows = {
            row["component"]: row
            for row in self.db.connection.execute(
                "SELECT * FROM voice_component_profiles WHERE account_id = ?", (account_id,)
            )
        }
        components = [
            self._status(account_id, component, rows.get(component), context)
            for component in COMPONENTS
        ]
        return StatusReport(
            context=context,
            components=components,
            end_to_end=self._end_to_end(components),
            generated_at=self.clock(),
        )

    def _row(self, account_id: str, component: Component):
        return self.db.connection.execute(
            "SELECT * FROM voice_component_profiles WHERE account_id = ? AND component = ?",
            (account_id, component),
        ).fetchone()

    def _view(self, account_id: str, component: Component, row) -> ComponentProfileView:
        if row is None:
            return ComponentProfileView(component=component)
        return ComponentProfileView(
            component=component,
            source_kind=row["source_kind"],
            adapter=row["adapter"],
            model_id=row["model_id"],
            base_url=row["base_url"],
            timeout_seconds=row["timeout_seconds"],
            headers=json.loads(row["headers"]),
            voice=row["voice"],
            credential_configured=bool(row["credential_ref"]),
            credential_hint=row["credential_hint"],
            state=row["state"],
            active=bool(row["active"]),
            placeholder=self._is_placeholder_row(row),
            tested_at=row["tested_at"],
        )

    def _status(
        self,
        account_id: str,
        component: Component,
        row,
        context: StatusContext = "synthetic_test",
    ) -> ComponentStatus:
        view = self._view(account_id, component, row)
        if row is None:
            return ComponentStatus(
                component=component,
                state="missing",
                health=Health(ok=False, code="not_configured"),
            )
        health = self._health(row) or Health(ok=False, code="not_configured")
        capability = (
            Capability.model_validate_json(row["capability"]) if row["capability"] else None
        )
        return ComponentStatus(
            component=component,
            state=row["state"],
            source_kind=row["source_kind"],
            active=bool(row["active"]),
            credential_configured=view.credential_configured,
            placeholder=view.placeholder,
            capability=capability,
            health=health,
            latency=self._window_latency(account_id, component, context, row),
        )

    def _window_latency(
        self, account_id: str, component: Component, context: StatusContext, row
    ) -> list[LatencyMetric]:
        if context == "current_call":
            return []
        parameters: tuple = (account_id, component)
        query = (
            "SELECT metric, value_ms FROM voice_latency_samples "
            "WHERE account_id = ? AND component = ?"
        )
        if context in WINDOW_SECONDS:
            query += " AND created_at >= ?"
            parameters += (self.clock() - WINDOW_SECONDS[context],)
        query += " ORDER BY created_at"
        samples: dict[str, list[float]] = {}
        for item in self.db.connection.execute(query, parameters):
            samples.setdefault(item["metric"], []).append(item["value_ms"])
        if not samples:
            return [LatencyMetric(**item) for item in json.loads(row["latency"] or "[]")]
        return [
            LatencyMetric(
                name=metric,
                current_ms=round(values[-1], 1),
                p95_ms=self._percentile(values, 0.95),
                target_ms=TARGETS.get(metric),
            )
            for metric, values in samples.items()
        ]

    @staticmethod
    def _percentile(values: list[float], quantile: float) -> float:
        ordered = sorted(values)
        index = min(len(ordered) - 1, max(0, math.ceil(quantile * len(ordered)) - 1))
        return round(ordered[index], 1)

    @staticmethod
    def _health(row) -> Health | None:
        return Health.model_validate_json(row["health"]) if row["health"] else None

    @staticmethod
    def _end_to_end(components: list[ComponentStatus]) -> LatencyMetric | None:
        current, p95, target = 0.0, 0.0, 0.0
        for status in components:
            metric = status.latency[0] if status.latency else None
            if metric is None or not status.health.ok:
                return None
            current += metric.current_ms or 0.0
            p95 += metric.p95_ms or 0.0
            target += metric.target_ms or 0.0
        return LatencyMetric(name="turn", current_ms=current, p95_ms=p95, target_ms=target or None)

    def _read_token(self, reference: str | None) -> str | None:
        if not reference:
            return None
        path = self.secret_dir / "voice" / reference
        if not path.is_file():
            return None
        return path.read_text(encoding="utf-8").strip() or None

    def _store_token(self, account_id: str, component: Component, token: str) -> tuple[str, str]:
        reference = f"{account_id}.{component}.token"
        directory = self.secret_dir / "voice"
        ensure_private_directory(directory)
        path = directory / reference
        temporary = directory / f".{reference}.tmp"
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            os.write(descriptor, token.encode())
        finally:
            os.close(descriptor)
        os.replace(temporary, path)
        ensure_private_file(path)
        hint = hashlib.sha256(token.encode()).hexdigest()[:8]
        return reference, hint
