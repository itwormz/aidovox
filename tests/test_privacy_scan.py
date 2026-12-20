"""The privacy scan that guards public files."""

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("privacy_scan", ROOT / "scripts" / "privacy_scan.py")
privacy_scan = importlib.util.module_from_spec(spec)
spec.loader.exec_module(privacy_scan)
EMAIL = privacy_scan.PATTERNS["email address"]


@pytest.mark.parametrize(
    "text",
    [
        "release@users.noreply.github.com",
        "admin@example.com",
        "x@mail.example.org",
        "a@pbx.invalid",
    ],
)
def test_documentation_addresses_are_allowed(text):
    assert not EMAIL.search(text)


# Joined at run time so this file does not trip the scan it tests.
@pytest.mark.parametrize(
    ("user", "domain"), [("someone", "mail-provider.com"), ("me", "notexample.com"), ("a", "b.ru")]
)
def test_mailboxes_are_reported(user, domain):
    assert EMAIL.search(f"{user}@{domain}")


def test_ignored_files_are_not_scanned():
    files = {path.relative_to(ROOT).as_posix() for path in privacy_scan.public_files()}
    assert "README.md" in files
    assert not any(name.startswith(".local/") for name in files)
