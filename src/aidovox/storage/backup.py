"""Full-instance backups: one password-sealed archive of the data directory.

A backup holds a consistent copy of the database (SQLite online backup, so the app keeps
running), the secrets and the call artifacts. Restoring never swaps files under a running
app: the archive is checked and unpacked into a staging directory, and the next start
moves it into place before the database opens. The replaced data is kept once, in
``restore-previous``.
"""

from __future__ import annotations

import io
import json
import os
import shutil
import sqlite3
import tarfile
import tempfile
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import BinaryIO

from .. import __version__
from .database import MIGRATIONS
from .filesystem import PRIVATE_DIRECTORY_MODE, PRIVATE_FILE_MODE, ensure_private_directory
from .sealed import SealedError, seal, unseal

FORMAT = "aidovox-backup/1"
MANIFEST = "manifest.json"
PENDING = "restore-pending"
PREVIOUS = "restore-previous"
WORK = "backup-work"
NOTE = f"{PENDING}.json"
SKIPPED = {PENDING, NOTE, PREVIOUS, WORK}
MAX_ARCHIVE = 8 << 30


class BackupError(ValueError):
    """A backup cannot be made or restored; the message is safe to show."""


def _database_name(data_dir: Path, database_path: Path) -> str:
    return database_path.relative_to(data_dir).as_posix()


def _work_dir(data_dir: Path) -> Path:
    work = data_dir / WORK
    ensure_private_directory(work)
    return work


def write_backup(data_dir: Path, database_path: Path, password: str, target: BinaryIO) -> dict:
    """Seal the whole data directory into ``target`` and return the manifest."""
    work = _work_dir(data_dir)
    database_name = _database_name(data_dir, database_path)
    with tempfile.TemporaryDirectory(dir=work) as scratch:
        snapshot = Path(scratch) / "database"
        source = sqlite3.connect(f"file:{database_path}?mode=ro", uri=True)
        copy = sqlite3.connect(snapshot)
        try:
            source.backup(copy)
            schema = copy.execute("SELECT MAX(version) FROM schema_migrations").fetchone()[0]
        finally:
            copy.close()
            source.close()
        manifest = {
            "format": FORMAT,
            "app_version": __version__,
            "schema": int(schema or 0),
            "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "database": database_name,
        }
        archive = Path(scratch) / "archive.tar.gz"
        with tarfile.open(archive, "w:gz") as tar:
            body = json.dumps(manifest, indent=2).encode()
            info = tarfile.TarInfo(MANIFEST)
            info.size, info.mode = len(body), PRIVATE_FILE_MODE
            tar.addfile(info, io.BytesIO(body))
            tar.add(snapshot, arcname=database_name)
            for path in sorted(data_dir.rglob("*")):
                relative = path.relative_to(data_dir)
                name = relative.as_posix()
                if (
                    relative.parts[0] in SKIPPED
                    or name.startswith(database_name)  # the live file and its -wal/-shm
                    or path.is_symlink()
                    or not (path.is_file() or path.is_dir())
                ):
                    continue
                tar.add(path, arcname=name, recursive=False)
        try:
            with archive.open("rb") as plain:
                seal(plain, target, password)
        except SealedError as error:
            raise BackupError(str(error)) from error
    return manifest


def _safe_member(member: tarfile.TarInfo) -> bool:
    path = PurePosixPath(member.name)
    return (
        (member.isfile() or member.isdir())
        and not path.is_absolute()
        and ".." not in path.parts
        and bool(path.parts)
        and path.parts[0] not in SKIPPED
    )


def stage_restore(data_dir: Path, source: BinaryIO, password: str) -> dict:
    """Check the archive and unpack it for the next start. Returns its manifest."""
    work = _work_dir(data_dir)
    with tempfile.TemporaryDirectory(dir=work) as scratch:
        archive = Path(scratch) / "archive.tar.gz"
        written = 0
        try:
            with archive.open("wb") as plain:
                for chunk in unseal(source, password):
                    written += len(chunk)
                    if written > MAX_ARCHIVE:
                        raise BackupError("The backup is too large")
                    plain.write(chunk)
        except SealedError as error:
            raise BackupError(str(error)) from error
        unpacked = Path(scratch) / "unpacked"
        unpacked.mkdir(mode=PRIVATE_DIRECTORY_MODE)
        try:
            with tarfile.open(archive, "r:gz") as tar:
                members = tar.getmembers()
                if not all(_safe_member(member) for member in members):
                    raise BackupError("The backup contains unexpected entries")
                tar.extractall(unpacked, members=members, filter="data")
        except (tarfile.TarError, OSError, EOFError) as error:
            raise BackupError("The backup archive is damaged") from error
        manifest = _read_manifest(unpacked)
        for path in unpacked.rglob("*"):
            os.chmod(path, PRIVATE_DIRECTORY_MODE if path.is_dir() else PRIVATE_FILE_MODE)
        (unpacked / MANIFEST).unlink()
        pending = data_dir / PENDING
        shutil.rmtree(pending, ignore_errors=True)
        unpacked.rename(pending)
        (data_dir / NOTE).write_text(json.dumps(manifest))
    return manifest


def _read_manifest(unpacked: Path) -> dict:
    try:
        manifest = json.loads((unpacked / MANIFEST).read_text())
    except (OSError, ValueError) as error:
        raise BackupError("The backup has no manifest") from error
    if manifest.get("format") != FORMAT:
        raise BackupError("Unsupported backup format")
    newest = max(version for version, _ in MIGRATIONS)
    if int(manifest.get("schema", 0)) > newest:
        raise BackupError("The backup comes from a newer AidoVox version; update first")
    database = manifest.get("database")
    plain_name = (
        isinstance(database, str) and "/" not in database and database not in {"", ".", ".."}
    )
    if not plain_name or database in SKIPPED or not (unpacked / database).is_file():
        raise BackupError("The backup has no database")
    return manifest


def pending_restore(data_dir: Path) -> dict | None:
    note = data_dir / NOTE
    if not (data_dir / PENDING).is_dir() or not note.is_file():
        return None
    return json.loads(note.read_text())


def cancel_restore(data_dir: Path) -> None:
    shutil.rmtree(data_dir / PENDING, ignore_errors=True)
    (data_dir / NOTE).unlink(missing_ok=True)


def apply_pending_restore(data_dir: Path, database_path: Path) -> dict | None:
    """Swap the staged data in. Call before anything opens the database."""
    manifest = pending_restore(data_dir)
    if manifest is None:
        return None
    pending, previous = data_dir / PENDING, data_dir / PREVIOUS
    shutil.rmtree(previous, ignore_errors=True)
    previous.mkdir(mode=PRIVATE_DIRECTORY_MODE)
    for entry in data_dir.iterdir():
        if entry.name not in SKIPPED:
            entry.rename(previous / entry.name)
    for entry in pending.iterdir():
        entry.rename(data_dir / entry.name)
    if manifest["database"] != _database_name(data_dir, database_path):
        (data_dir / manifest["database"]).rename(database_path)  # the file name changed since
    cancel_restore(data_dir)
    return manifest
