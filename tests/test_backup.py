"""Sealed backups: the archive format, staging a restore and the administrator routes."""

import io
import json
import sqlite3
import tarfile
from unittest.mock import patch
from urllib.parse import quote

import pytest

from aidovox.storage.backup import (
    NOTE,
    PENDING,
    PREVIOUS,
    BackupError,
    apply_pending_restore,
    pending_restore,
    stage_restore,
    write_backup,
)
from aidovox.storage.database import MIGRATIONS
from aidovox.storage.sealed import CHUNK, SealedError, seal, unseal

PASSWORD = "synthetic-backup-password"


def sealed(data: bytes, password: str = PASSWORD) -> bytes:
    out = io.BytesIO()
    seal(io.BytesIO(data), out, password)
    return out.getvalue()


def opened(blob: bytes, password: str = PASSWORD) -> bytes:
    return b"".join(unseal(io.BytesIO(blob), password))


@pytest.mark.parametrize("size", [0, 10, CHUNK, CHUNK * 2 + 5])
def test_sealed_round_trip(size):
    data = bytes(range(256)) * (size // 256) + b"x" * (size % 256)
    blob = sealed(data)
    assert data[:64] not in blob or not data
    assert opened(blob) == data


def test_sealed_rejects_wrong_password_tampering_and_truncation():
    blob = sealed(b"synthetic" * 400_000)
    with pytest.raises(SealedError):
        opened(blob, "another-password")
    damaged = bytearray(blob)
    damaged[-40] ^= 1
    with pytest.raises(SealedError):
        opened(bytes(damaged))
    # Cutting whole chunks off must fail too: the last chunk carries a final flag.
    first = 16 + 24 + 4 + CHUNK + 16
    with pytest.raises(SealedError):
        opened(blob[:first])
    with pytest.raises(SealedError):
        opened(b"not a backup at all")
    with pytest.raises(SealedError):
        sealed(b"data", "short")


def make_instance(root):
    root.mkdir()
    (root / "secrets").mkdir(mode=0o700)
    (root / "secrets" / "token").write_text("synthetic-secret")
    (root / "artifacts").mkdir()
    (root / "artifacts" / "call.wav").write_bytes(b"RIFF-synthetic")
    database = root / "aidovox.sqlite3"
    connection = sqlite3.connect(database)
    connection.execute("CREATE TABLE schema_migrations (version INTEGER)")
    connection.execute("INSERT INTO schema_migrations VALUES (3)")
    connection.execute("CREATE TABLE notes (text TEXT)")
    connection.execute("INSERT INTO notes VALUES ('original')")
    connection.commit()
    connection.close()
    return database


def test_backup_stage_and_apply(tmp_path):
    source = tmp_path / "source"
    database = make_instance(source)
    blob = io.BytesIO()
    manifest = write_backup(source, database, PASSWORD, blob)
    assert manifest["schema"] == 3 and manifest["database"] == "aidovox.sqlite3"

    target = tmp_path / "target"
    target_db = make_instance(target)
    (target / "artifacts" / "call.wav").write_bytes(b"newer")
    (target / "only-here").write_text("kept in previous")
    connection = sqlite3.connect(target_db)
    connection.execute("UPDATE notes SET text = 'replaced'")
    connection.commit()
    connection.close()

    blob.seek(0)
    with pytest.raises(BackupError):
        stage_restore(target, io.BytesIO(blob.getvalue()), "wrong-password")
    assert pending_restore(target) is None

    staged = stage_restore(target, blob, PASSWORD)
    assert staged["created_at"] == manifest["created_at"]
    assert pending_restore(target) == staged
    assert (target / "artifacts" / "call.wav").read_bytes() == b"newer"  # nothing applied yet

    assert apply_pending_restore(target, target_db) == staged
    assert (target / "artifacts" / "call.wav").read_bytes() == b"RIFF-synthetic"
    assert (target / "secrets" / "token").read_text() == "synthetic-secret"
    assert (target / "secrets").stat().st_mode & 0o777 == 0o700
    assert (target / "secrets" / "token").stat().st_mode & 0o777 == 0o600
    assert not (target / "only-here").exists()
    assert (target / PREVIOUS / "only-here").read_text() == "kept in previous"
    assert not (target / PENDING).exists() and not (target / NOTE).exists()
    rows = sqlite3.connect(target_db).execute("SELECT text FROM notes").fetchall()
    assert rows == [("original",)]
    assert apply_pending_restore(target, target_db) is None


def forged(tmp_path, members, manifest=None):
    """A correctly sealed archive with arbitrary content."""
    plain = io.BytesIO()
    with tarfile.open(fileobj=plain, mode="w:gz") as tar:
        body = json.dumps(
            manifest or {"format": "aidovox-backup/1", "schema": 1, "database": "aidovox.sqlite3"}
        ).encode()
        for name, data in [("manifest.json", body), *members]:
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return io.BytesIO(sealed(plain.getvalue()))


@pytest.mark.parametrize(
    ("members", "manifest"),
    [
        ([("../escape", b"x"), ("aidovox.sqlite3", b"x")], None),
        ([("/etc/escape", b"x"), ("aidovox.sqlite3", b"x")], None),
        ([("restore-pending/x", b"x"), ("aidovox.sqlite3", b"x")], None),
        ([("other", b"x")], None),
        ([("aidovox.sqlite3", b"x")], {"format": "aidovox-backup/1", "database": "../x"}),
        ([("aidovox.sqlite3", b"x")], {"format": "something-else", "database": "aidovox.sqlite3"}),
        (
            [("aidovox.sqlite3", b"x")],
            {"format": "aidovox-backup/1", "schema": 10_000, "database": "aidovox.sqlite3"},
        ),
    ],
)
def test_restore_rejects_unsafe_archives(tmp_path, members, manifest):
    assert max(version for version, _ in MIGRATIONS) < 10_000
    target = tmp_path / "target"
    target.mkdir()
    with pytest.raises(BackupError):
        stage_restore(target, forged(tmp_path, members, manifest), PASSWORD)
    assert pending_restore(target) is None
    assert not (tmp_path / "escape").exists()


def test_backup_routes_need_an_administrator_session(instance):
    app, client, *_ = instance
    assert client.post("/api/backup", json={"password": "short"}).status_code == 422
    response = client.post("/api/backup", json={"password": PASSWORD})
    assert response.status_code == 200
    assert response.headers["content-disposition"].startswith(
        'attachment; filename="aidovox-backup-'
    )
    blob = response.content
    assert not list((app.state.settings.data_dir / "backup-work").iterdir())

    csrf = client.headers.pop("X-CSRF-Token")
    assert client.post("/api/backup", json={"password": PASSWORD}).status_code == 403
    client.headers["X-CSRF-Token"] = csrf

    key = client.post(
        "/auth/admin/api-keys", json={"name": "agent", "scopes": ["tasks:read", "tasks:write"]}
    ).json()["token"]
    bearer = {"Authorization": f"Bearer {key}", "Cookie": ""}
    client.cookies.clear()
    assert client.post("/api/backup", json={"password": PASSWORD}, headers=bearer).status_code in {
        401,
        403,
    }
    assert client.get("/api/backup/restore", headers=bearer).status_code in {401, 403}

    login = client.post(
        "/auth/login",
        json={"username": "synthetic-admin", "password": "synthetic-admin-password"},
    ).json()
    client.headers["X-CSRF-Token"] = login["csrf_token"]

    assert client.post("/api/backup/restore/apply").status_code == 409
    wrong = {"X-Backup-Password": "wrong-password"}
    assert client.post("/api/backup/restore", content=blob, headers=wrong).status_code == 422
    encoded = {"X-Backup-Password": quote("synthetic backup пароль")}
    unicode_blob = client.post("/api/backup", json={"password": "synthetic backup пароль"}).content
    staged = client.post("/api/backup/restore", content=unicode_blob, headers=encoded)
    assert staged.status_code == 200
    assert client.get("/api/backup/restore").json()["pending"]["format"] == "aidovox-backup/1"
    assert client.delete("/api/backup/restore").json() == {"pending": None}
    assert client.get("/api/backup/restore").json() == {"pending": None}

    good = {"X-Backup-Password": PASSWORD}
    assert client.post("/api/backup/restore", content=blob, headers=good).status_code == 200
    with patch("aidovox.web.backup._stop_soon") as stop:
        assert client.post("/api/backup/restore/apply").status_code == 202
    stop.assert_called_once()


def test_cli_backup_and_restore(tmp_path, monkeypatch):
    from aidovox.__main__ import main

    data = tmp_path / "data"
    make_instance(data)
    archive = tmp_path / "instance.avbk"
    monkeypatch.setenv("AIDOVOX_DATA_DIR", str(data))
    monkeypatch.setenv("AIDOVOX_BACKUP_PASSWORD", PASSWORD)
    monkeypatch.setattr("sys.argv", ["aidovox", "backup", "-o", str(archive)])
    main()
    assert archive.stat().st_mode & 0o777 == 0o600
    monkeypatch.setattr("sys.argv", ["aidovox", "restore", str(archive)])
    main()
    assert pending_restore(data)["database"] == "aidovox.sqlite3"
    monkeypatch.setenv("AIDOVOX_BACKUP_PASSWORD", "wrong-password")
    with pytest.raises(SystemExit, match="Wrong password"):
        main()
