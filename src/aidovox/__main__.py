from __future__ import annotations

import argparse
import getpass
import os
import sys

import uvicorn

from . import __version__
from .auth import create_recovery_token
from .config import Settings
from .storage.backup import BackupError, stage_restore, write_backup
from .storage.database import Database
from .storage.filesystem import ensure_private_directory


def generate_recovery_token(settings: Settings) -> None:
    ensure_private_directory(settings.data_dir)
    ensure_private_directory(settings.secret_dir)
    database = Database(settings.database_path)
    database.open()
    try:
        token = create_recovery_token(database, settings.secret_dir)
    finally:
        database.close()
    print(token)


def backup_password(*, confirm: bool) -> str:
    """AIDOVOX_BACKUP_PASSWORD for scripts, otherwise ask on the terminal."""
    if password := os.environ.get("AIDOVOX_BACKUP_PASSWORD"):
        return password
    if not sys.stdin.isatty():
        raise SystemExit("Set AIDOVOX_BACKUP_PASSWORD or run in a terminal")
    password = getpass.getpass("Backup password: ")
    if confirm and getpass.getpass("Repeat the password: ") != password:
        raise SystemExit("The passwords differ")
    return password


def backup(settings: Settings, output: str) -> None:
    password = backup_password(confirm=True)
    try:
        if output == "-":
            manifest = write_backup(
                settings.data_dir, settings.database_path, password, sys.stdout.buffer
            )
        else:
            with open(output, "xb") as target:
                os.chmod(output, 0o600)
                manifest = write_backup(settings.data_dir, settings.database_path, password, target)
    except BackupError as error:
        raise SystemExit(str(error)) from error
    print(f"Backup of {manifest['created_at']} written", file=sys.stderr)


def restore(settings: Settings, source: str) -> None:
    password = backup_password(confirm=False)
    try:
        if source == "-":
            manifest = stage_restore(settings.data_dir, sys.stdin.buffer, password)
        else:
            with open(source, "rb") as stream:
                manifest = stage_restore(settings.data_dir, stream, password)
    except BackupError as error:
        raise SystemExit(str(error)) from error
    print(
        f"Backup of {manifest['created_at']} is ready. Restart AidoVox to restore it;"
        " the current data is kept in restore-previous.",
        file=sys.stderr,
    )


def main() -> None:
    parser = argparse.ArgumentParser(prog="aidovox")
    parser.add_argument("--version", action="version", version=f"AidoVox {__version__}")
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("serve", help="run the web app (default)")
    commands.add_parser("recovery-token", help="print a one-time administrator recovery token")
    save = commands.add_parser("backup", help="write a password-sealed backup")
    save.add_argument("-o", "--output", default="-", help="file to create, or - for stdout")
    load = commands.add_parser("restore", help="stage a backup for the next start")
    load.add_argument("source", nargs="?", default="-", help="backup file, or - for stdin")
    arguments = parser.parse_args()
    settings = Settings.from_env()
    if arguments.command == "recovery-token":
        generate_recovery_token(settings)
        return
    if arguments.command == "backup":
        backup(settings, arguments.output)
        return
    if arguments.command == "restore":
        restore(settings, arguments.source)
        return
    uvicorn.run(
        "aidovox.app:create_app",
        factory=True,
        host=settings.web_bind,
        port=settings.web_port,
        ssl_certfile=str(settings.tls_cert_file) if settings.tls_cert_file else None,
        ssl_keyfile=str(settings.tls_key_file) if settings.tls_key_file else None,
    )


if __name__ == "__main__":
    main()
