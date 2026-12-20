from __future__ import annotations

import base64
import difflib
import io
import json
import math
import os
import re
import sys
import time
import uuid
import wave
from array import array
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from ..storage.database import Database
from ..storage.filesystem import ensure_private_directory, ensure_private_file
from .contracts import (
    VoiceError,
    VoiceProfileCreate,
    VoiceProfileView,
    VoiceReferenceView,
    VoiceReferenceWrite,
)

SILENCE_THRESHOLD = int(0.005 * 32768)
CLIPPING_LEVEL = 32760
MIN_DURATION_MS = 1000
MAX_DURATION_MS = 30000
MIN_RMS_DBFS = -40.0
MAX_CLIPPING_RATIO = 0.01
MAX_SILENCE_RATIO = 0.9
TRANSCRIPT_MATCH_RATIO = 0.6


def _timestamp() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _dbfs(value: float) -> float:
    if value <= 0:
        return -120.0
    return round(20 * math.log10(value / 32768), 1)


def analyze_wav(data: bytes) -> tuple[int, dict[str, object]]:
    try:
        with wave.open(io.BytesIO(data), "rb") as handle:
            channels = handle.getnchannels()
            width = handle.getsampwidth()
            rate = handle.getframerate()
            frames = handle.getnframes()
            raw = handle.readframes(frames)
    except (wave.Error, EOFError) as error:
        raise VoiceError("invalid_audio") from error
    if width != 2 or rate <= 0 or not raw:
        raise VoiceError("unsupported_audio_format")
    samples = array("h")
    samples.frombytes(raw[: len(raw) - (len(raw) % 2)])
    if sys.byteorder == "big":
        samples.byteswap()
    duration_ms = int(round(1000 * frames / rate))
    peak = max((abs(sample) for sample in samples), default=0)
    rms = math.sqrt(sum(sample * sample for sample in samples) / len(samples)) if samples else 0.0
    clipping_ratio = (
        sum(1 for sample in samples if abs(sample) >= CLIPPING_LEVEL) / len(samples)
        if samples
        else 0.0
    )
    silence_ratio = (
        sum(1 for sample in samples if abs(sample) < SILENCE_THRESHOLD) / len(samples)
        if samples
        else 1.0
    )
    issues: list[str] = []
    if duration_ms < MIN_DURATION_MS:
        issues.append("too_short")
    if duration_ms > MAX_DURATION_MS:
        issues.append("too_long")
    if clipping_ratio > MAX_CLIPPING_RATIO:
        issues.append("clipping")
    if _dbfs(rms) < MIN_RMS_DBFS:
        issues.append("too_quiet")
    if silence_ratio > MAX_SILENCE_RATIO:
        issues.append("mostly_silence")
    quality: dict[str, object] = {
        "ok": not issues,
        "issues": issues,
        "duration_ms": duration_ms,
        "rms_dbfs": _dbfs(rms),
        "peak_dbfs": _dbfs(float(peak)),
        "clipping_ratio": round(clipping_ratio, 4),
        "silence_ratio": round(silence_ratio, 4),
        "channels": channels,
        "sample_rate": rate,
    }
    return duration_ms, quality


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", "", text.casefold())).strip()


class VoiceProfileService:
    """Voice reference profiles: upload, quality checks, STT verification, activation."""

    def __init__(
        self,
        database: Database,
        artifact_dir: Path,
        clock: Callable[[], float] = time.time,
    ):
        self.db = database
        self.artifact_dir = artifact_dir
        self.clock = clock

    def list_profiles(self, account_id: str) -> list[VoiceProfileView]:
        rows = self.db.connection.execute(
            "SELECT * FROM voice_profiles WHERE account_id = ? ORDER BY created_at",
            (account_id,),
        ).fetchall()
        return [self._profile_view(account_id, row) for row in rows]

    def create_profile(self, account_id: str, payload: VoiceProfileCreate) -> VoiceProfileView:
        profile_id = uuid.uuid4().hex
        now = _timestamp()
        with self.db.transaction() as connection:
            connection.execute(
                "INSERT INTO voice_profiles"
                "(id, account_id, display_name, consent_confirmed, active, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, 0, ?, ?)",
                (
                    profile_id,
                    account_id,
                    payload.display_name,
                    int(payload.consent_confirmed),
                    now,
                    now,
                ),
            )
        return self.get_profile(account_id, profile_id)

    def get_profile(self, account_id: str, profile_id: str) -> VoiceProfileView:
        row = self._profile_row(account_id, profile_id)
        if row is None:
            raise VoiceError("voice_profile_not_found", 404)
        return self._profile_view(account_id, row)

    def has_active(self, account_id: str) -> bool:
        return (
            self.db.connection.execute(
                "SELECT 1 FROM voice_profiles WHERE account_id = ? AND active = 1 LIMIT 1",
                (account_id,),
            ).fetchone()
            is not None
        )

    def delete_profile(self, account_id: str, profile_id: str) -> None:
        row = self._profile_row(account_id, profile_id)
        if row is None:
            raise VoiceError("voice_profile_not_found", 404)
        with self.db.transaction() as connection:
            connection.execute(
                "DELETE FROM voice_profiles WHERE account_id = ? AND id = ?",
                (account_id, profile_id),
            )
        self._remove_artifacts(profile_id)

    def add_reference(
        self, account_id: str, profile_id: str, payload: VoiceReferenceWrite
    ) -> VoiceProfileView:
        if self._profile_row(account_id, profile_id) is None:
            raise VoiceError("voice_profile_not_found", 404)
        try:
            audio = base64.b64decode(payload.audio_base64, validate=True)
        except ValueError as error:
            raise VoiceError("invalid_audio") from error
        duration_ms, quality = analyze_wav(audio)
        reference_id = uuid.uuid4().hex
        directory = self.artifact_dir / "voice" / profile_id
        ensure_private_directory(directory)
        path = directory / f"{reference_id}.wav"
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            os.write(descriptor, audio)
        finally:
            os.close(descriptor)
        ensure_private_file(path)
        now = _timestamp()
        relative = f"voice/{profile_id}/{reference_id}.wav"
        with self.db.transaction() as connection:
            connection.execute(
                "INSERT INTO voice_references"
                "(id, profile_id, account_id, locale, artifact_path, transcript, duration_ms, "
                "quality, status, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, "
                "'draft', ?, ?)",
                (
                    reference_id,
                    profile_id,
                    account_id,
                    payload.locale,
                    relative,
                    payload.transcript,
                    duration_ms,
                    json.dumps(quality, sort_keys=True),
                    now,
                    now,
                ),
            )
        return self.get_profile(account_id, profile_id)

    def read_audio(self, account_id: str, reference_id: str) -> bytes:
        row = self._reference_row(account_id, reference_id)
        if row is None:
            raise VoiceError("voice_reference_not_found", 404)
        return self._artifact_path(row["artifact_path"]).read_bytes()

    def verify_reference(
        self, account_id: str, reference_id: str, recognized: str
    ) -> VoiceReferenceView:
        row = self._reference_row(account_id, reference_id)
        if row is None:
            raise VoiceError("voice_reference_not_found", 404)
        expected = row["transcript"]
        if not expected:
            raise VoiceError("reference_transcript_required")
        ratio = difflib.SequenceMatcher(None, _normalize(expected), _normalize(recognized)).ratio()
        quality_ok = bool(json.loads(row["quality"]).get("ok"))
        status = "verified" if quality_ok and ratio >= TRANSCRIPT_MATCH_RATIO else "failed"
        with self.db.transaction() as connection:
            connection.execute(
                "UPDATE voice_references SET status = ?, recognized = ?, match_ratio = ?, "
                "updated_at = ? WHERE id = ?",
                (status, recognized, ratio, _timestamp(), reference_id),
            )
        return self._reference_view(self._reference_row(account_id, reference_id))

    def delete_reference(self, account_id: str, reference_id: str) -> None:
        row = self._reference_row(account_id, reference_id)
        if row is None:
            raise VoiceError("voice_reference_not_found", 404)
        with self.db.transaction() as connection:
            connection.execute("DELETE FROM voice_references WHERE id = ?", (reference_id,))
        path = self._artifact_path(row["artifact_path"])
        if path.is_file():
            path.unlink()

    def activate_profile(self, account_id: str, profile_id: str) -> VoiceProfileView:
        row = self._profile_row(account_id, profile_id)
        if row is None:
            raise VoiceError("voice_profile_not_found", 404)
        if not row["consent_confirmed"]:
            raise VoiceError("consent_required")
        verified = self.db.connection.execute(
            "SELECT COUNT(*) FROM voice_references WHERE profile_id = ? AND status = 'verified'",
            (profile_id,),
        ).fetchone()[0]
        if not verified:
            raise VoiceError("verified_reference_required")
        with self.db.transaction() as connection:
            connection.execute(
                "UPDATE voice_profiles SET active = 0 WHERE account_id = ?", (account_id,)
            )
            connection.execute(
                "UPDATE voice_profiles SET active = 1, updated_at = ? WHERE id = ?",
                (_timestamp(), profile_id),
            )
        return self.get_profile(account_id, profile_id)

    def _artifact_path(self, relative: str) -> Path:
        return self.artifact_dir / relative

    def _remove_artifacts(self, profile_id: str) -> None:
        directory = self.artifact_dir / "voice" / profile_id
        if not directory.is_dir():
            return
        for path in directory.iterdir():
            if path.is_file():
                path.unlink()
        directory.rmdir()

    def _profile_row(self, account_id: str, profile_id: str):
        return self.db.connection.execute(
            "SELECT * FROM voice_profiles WHERE account_id = ? AND id = ?",
            (account_id, profile_id),
        ).fetchone()

    def _reference_row(self, account_id: str, reference_id: str):
        return self.db.connection.execute(
            "SELECT * FROM voice_references WHERE account_id = ? AND id = ?",
            (account_id, reference_id),
        ).fetchone()

    def _profile_view(self, account_id: str, row) -> VoiceProfileView:
        references = self.db.connection.execute(
            "SELECT * FROM voice_references WHERE profile_id = ? ORDER BY created_at",
            (row["id"],),
        ).fetchall()
        return VoiceProfileView(
            id=row["id"],
            display_name=row["display_name"],
            consent_confirmed=bool(row["consent_confirmed"]),
            active=bool(row["active"]),
            references=[self._reference_view(item) for item in references],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    @staticmethod
    def _reference_view(row) -> VoiceReferenceView:
        return VoiceReferenceView(
            id=row["id"],
            locale=row["locale"],
            transcript=row["transcript"],
            recognized=row["recognized"],
            match_ratio=row["match_ratio"],
            duration_ms=row["duration_ms"],
            quality=json.loads(row["quality"]),
            status=row["status"],
            created_at=row["created_at"],
        )
