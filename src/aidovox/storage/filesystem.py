from __future__ import annotations

import os
import stat
from pathlib import Path

PRIVATE_DIRECTORY_MODE = 0o700
PRIVATE_FILE_MODE = 0o600


class UnsafePermissionsError(PermissionError):
    """Raised when a sensitive runtime path is accessible too broadly."""


def ensure_private_directory(path: Path) -> None:
    path.mkdir(mode=PRIVATE_DIRECTORY_MODE, parents=True, exist_ok=True)
    os.chmod(path, PRIVATE_DIRECTORY_MODE)
    _require_mode(path, PRIVATE_DIRECTORY_MODE)


def ensure_private_file(path: Path) -> None:
    os.chmod(path, PRIVATE_FILE_MODE)
    _require_mode(path, PRIVATE_FILE_MODE)


def _require_mode(path: Path, expected: int) -> None:
    actual = stat.S_IMODE(path.stat().st_mode)
    if actual != expected:
        raise UnsafePermissionsError(
            f"Unsafe permissions for {path.name}: expected {expected:o}, got {actual:o}"
        )
