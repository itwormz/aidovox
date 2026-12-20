"""Fail when a file that would be published looks like it holds private data.

Checks the files git would commit (tracked plus untracked, ignored ones excluded), or every
text file outside the skipped directories when git is unavailable.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP_PARTS = {
    ".git",
    ".local",
    ".pytest_cache",
    ".reports",
    ".ruff_cache",
    ".venv",
    "__pycache__",
    "artifacts",
    "data",
    "generated",
    "models",
    "node_modules",
    "recordings",
    "reports",
    "runs",
    "secrets",
    "transcripts",
}
SKIP_FILES = {Path(__file__).resolve()}
TEXT_SUFFIXES = {
    ".css",
    ".html",
    ".js",
    ".json",
    ".md",
    ".mjs",
    ".py",
    ".toml",
    ".yaml",
    ".yml",
}
PATTERNS = {
    # Documentation domains and GitHub's no-reply addresses are not anyone's mailbox.
    "email address": re.compile(
        r"\b[A-Z0-9._%+-]+@(?!(?:users\.)?noreply\.github\.com\b"
        r"|(?:[A-Z0-9-]+\.)*example\.(?:com|org|net)\b"
        r"|[A-Z0-9.-]+\.(?:invalid|test|example)\b)"
        r"[A-Z0-9.-]+\.[A-Z]{2,}\b",
        re.I,
    ),
    "international phone number": re.compile(r"(?<!\w)\+\d{8,15}\b"),
    "absolute user path": re.compile(r"/(?:Users|home)/[^/\s]+/"),
    "private key": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
}


def _candidates() -> list[Path]:
    try:
        listed = subprocess.run(
            ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
            cwd=ROOT,
            capture_output=True,
            check=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        return list(ROOT.rglob("*"))
    return [ROOT / name for name in listed.decode().split("\0") if name]


def public_files() -> list[Path]:
    return [
        path
        for path in _candidates()
        if path.is_file()
        and path.suffix in TEXT_SUFFIXES
        and path.resolve() not in SKIP_FILES
        and not SKIP_PARTS.intersection(path.relative_to(ROOT).parts)
    ]


def main() -> int:
    findings: list[str] = []
    for path in public_files():
        content = path.read_text(encoding="utf-8", errors="replace")
        for label, pattern in PATTERNS.items():
            if pattern.search(content):
                findings.append(f"{path.relative_to(ROOT)}: possible {label}")
    if findings:
        print("\n".join(findings), file=sys.stderr)
        return 1
    print(f"Privacy scan passed: {len(public_files())} public text files checked.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
