"""The release helper in scripts/release.py and the repository's own changelog."""

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("release", ROOT / "scripts" / "release.py")
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)

CHANGELOG = """# Changelog

## [Unreleased]

### Added

- A synthetic feature.

### Fixed

- A synthetic fix.

## [0.0.1] - 2026-01-01

### Added

- The first release.

[Unreleased]: https://github.com/itwormz/aidovox/compare/v0.0.1...dev
[0.0.1]: https://github.com/itwormz/aidovox/releases/tag/v0.0.1
"""
PYPROJECT = '[project]\nname = "aidovox"\nversion = "0.0.1"\n'


def test_repository_changelog_has_notes_for_the_current_version():
    changelog = (ROOT / "CHANGELOG.md").read_text()
    version = release.current_version((ROOT / "pyproject.toml").read_text())
    assert release.notes(changelog, version).strip()


def test_prepare_dates_the_notes_and_bumps_the_version():
    changelog, pyproject = release.prepare(CHANGELOG, PYPROJECT, "0.0.2", "2026-02-03")
    assert 'version = "0.0.2"' in pyproject
    assert "## [Unreleased]\n\n## [0.0.2] - 2026-02-03\n\n### Added" in changelog
    assert release.notes(changelog, "0.0.2").startswith("### Added\n\n- A synthetic feature.")
    assert release.notes(changelog, "0.0.1") == "### Added\n\n- The first release.\n"
    assert "[Unreleased]: https://github.com/itwormz/aidovox/compare/v0.0.2...dev" in changelog
    assert "[0.0.2]: https://github.com/itwormz/aidovox/compare/v0.0.1...v0.0.2" in changelog
    assert "[0.0.1]: https://github.com/itwormz/aidovox/releases/tag/v0.0.1" in changelog
    release.check(changelog)


@pytest.mark.parametrize("version", ["0.0.1", "0.0.0", "1.0", "v0.0.2", "0.0.2-rc1"])
def test_prepare_rejects_versions_that_are_not_newer_releases(version):
    with pytest.raises(release.ReleaseError):
        release.prepare(CHANGELOG, PYPROJECT, version, "2026-02-03")


def test_prepare_needs_notes():
    empty = CHANGELOG.replace(
        "### Added\n\n- A synthetic feature.\n\n### Fixed\n\n- A synthetic fix.\n\n", ""
    )
    with pytest.raises(release.ReleaseError, match="Unreleased"):
        release.prepare(empty, PYPROJECT, "0.0.2", "2026-02-03")


@pytest.mark.parametrize(
    "broken",
    [
        CHANGELOG.replace("### Fixed", "### Bugs"),
        CHANGELOG.replace("### Added\n\n- A synthetic", "### Fixed\n\n- A synthetic", 1),
        CHANGELOG.replace("## [0.0.1] - 2026-01-01", "## [0.0.1]"),
        CHANGELOG.replace("## [Unreleased]", "## [Next]"),
    ],
)
def test_check_rejects_broken_changelogs(broken):
    with pytest.raises(release.ReleaseError):
        release.check(broken)
