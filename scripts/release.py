"""Release helper for CHANGELOG.md and the package version.

    python scripts/release.py check            # changelog headings are in order
    python scripts/release.py prepare 0.0.2    # set the version, date the Unreleased notes
    python scripts/release.py notes 0.0.2      # print that version's changelog section

The release workflows call it; run it locally to see what a release will publish.
"""

from __future__ import annotations

import re
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHANGELOG = ROOT / "CHANGELOG.md"
PYPROJECT = ROOT / "pyproject.toml"
REPOSITORY = "https://github.com/itwormz/aidovox"
UNRELEASED = "Unreleased"
SECTIONS = ("Added", "Changed", "Deprecated", "Removed", "Fixed", "Security", "Refactored")
SEMVER = re.compile(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)")
VERSION_HEADING = re.compile(r"^## \[([^\]]+)\](?: - (\d{4}-\d{2}-\d{2}))?$")
LINK = re.compile(r"^\[[^\]]+\]: ")


class ReleaseError(ValueError):
    """The changelog or the version cannot be released as asked."""


def _versions(text: str) -> list[tuple[str, int, int]]:
    """(name, heading line, end line) for every ``## [x]`` section, links excluded."""
    lines = text.splitlines()
    starts = [(i, m.group(1)) for i, line in enumerate(lines) if (m := VERSION_HEADING.match(line))]
    end_of_notes = next((i for i, line in enumerate(lines) if LINK.match(line)), len(lines))
    bounds = [i for i, _ in starts[1:]] + [end_of_notes]
    return [(name, start, end) for (start, name), end in zip(starts, bounds, strict=True)]


def _key(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split("."))


def check(text: str) -> None:
    lines = text.splitlines()
    versions = _versions(text)
    if not versions or versions[0][0] != UNRELEASED:
        raise ReleaseError("CHANGELOG.md must start with ## [Unreleased]")
    released = [name for name, *_ in versions[1:]]
    for name in released:
        if not SEMVER.fullmatch(name):
            raise ReleaseError(f"Not a release version: {name}")
    if [_key(v) for v in released] != sorted((_key(v) for v in released), reverse=True):
        raise ReleaseError("Releases must be listed newest first")
    for name, start, end in versions:
        if name != UNRELEASED and not VERSION_HEADING.match(lines[start]).group(2):
            raise ReleaseError(f"Release {name} has no date")
        headings = [line[4:].strip() for line in lines[start + 1 : end] if line.startswith("### ")]
        unknown = [heading for heading in headings if heading not in SECTIONS]
        if unknown:
            raise ReleaseError(f"{name}: unknown section {unknown[0]}")
        order = [SECTIONS.index(heading) for heading in headings]
        if order != sorted(set(order)):
            raise ReleaseError(
                f"{name}: sections must appear once, in the order {', '.join(SECTIONS)}"
            )


def notes(text: str, version: str) -> str:
    check(text)
    lines = text.splitlines()
    for name, start, end in _versions(text):
        if name == version:
            body = "\n".join(lines[start + 1 : end]).strip()
            if not body:
                raise ReleaseError(f"Release {version} has no notes")
            return body + "\n"
    raise ReleaseError(f"CHANGELOG.md has no section for {version}")


def current_version(pyproject: str) -> str:
    match = re.search(r'^version = "([^"]+)"$', pyproject, re.MULTILINE)
    if not match:
        raise ReleaseError("pyproject.toml has no version")
    return match.group(1)


def prepare(changelog: str, pyproject: str, version: str, today: str) -> tuple[str, str]:
    """Return the changelog and pyproject.toml for ``version``."""
    if not SEMVER.fullmatch(version):
        raise ReleaseError(f"Not a release version: {version}")
    check(changelog)
    previous = current_version(pyproject)
    if _key(version) <= _key(previous):
        raise ReleaseError(f"{version} is not newer than {previous}")
    lines = changelog.splitlines()
    _, start, end = _versions(changelog)[0]
    if not "\n".join(lines[start + 1 : end]).strip():
        raise ReleaseError("Add release notes under ## [Unreleased] first")
    lines[start : start + 1] = [f"## [{UNRELEASED}]", "", f"## [{version}] - {today}"]
    links = [line for line in lines if LINK.match(line)]
    body = [line for line in lines if not LINK.match(line)]
    while body and not body[-1].strip():
        body.pop()
    kept = [line for line in links if not line.startswith(f"[{UNRELEASED}]: ")]
    new_links = [
        f"[{UNRELEASED}]: {REPOSITORY}/compare/v{version}...dev",
        f"[{version}]: {REPOSITORY}/compare/v{previous}...v{version}",
    ]
    changelog = "\n".join([*body, "", *new_links, *kept]) + "\n"
    pyproject = pyproject.replace(f'version = "{previous}"', f'version = "{version}"', 1)
    return changelog, pyproject


def main(argv: list[str]) -> None:
    command, *rest = argv or ["check"]
    try:
        if command == "check" and not rest:
            check(CHANGELOG.read_text())
        elif command == "notes" and len(rest) == 1:
            sys.stdout.write(notes(CHANGELOG.read_text(), rest[0]))
        elif command == "prepare" and len(rest) == 1:
            today = datetime.now(UTC).date().isoformat()
            changelog, pyproject = prepare(
                CHANGELOG.read_text(), PYPROJECT.read_text(), rest[0], today
            )
            CHANGELOG.write_text(changelog)
            PYPROJECT.write_text(pyproject)
        elif command == "version" and not rest:
            print(current_version(PYPROJECT.read_text()))
        else:
            raise SystemExit(__doc__)
    except ReleaseError as error:
        raise SystemExit(f"release: {error}") from error


if __name__ == "__main__":
    main(sys.argv[1:])
