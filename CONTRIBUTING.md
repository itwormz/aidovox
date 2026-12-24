# Contributing

English and Russian are both welcome in issues and pull requests.

## Report a problem or suggest a change

Use the [issue forms](https://github.com/itwormz/aidovox/issues/new/choose). Issues
are public: remove API keys, SIP passwords, phone numbers, names, recordings and
transcripts first. Report a suspected vulnerability privately, as the
[security policy](SECURITY.md) describes.

## Pull requests

1. Open an issue to discuss substantial changes. Small documentation fixes can go
   straight to a pull request.
2. Target the `dev` integration branch. See [Branches and names](#branches-and-names)
   for what goes to `main` and how to name a pull request.
3. Keep each commit focused and follow [Conventional Commits](https://www.conventionalcommits.org/),
   for example `fix(telephony): keep the line after a failed check` or
   `docs: clarify the backup password`.
4. Update tests, both READMEs and both interface languages when you change the
   behaviour they describe. Use synthetic data in fixtures and screenshots. Leave
   version bumps to the maintainer.
5. Describe the user-facing change, the checks you ran and where you tried it.

## Branches and names

Name pull requests and commits `<type>(<scope>): <change>`. The scope is optional,
for example `calls`, `telephony`, `voice`, `ui`, `mcp`, `docker` or `release`. The
**PR rules** check enforces the pull request title.

| Type | Use for | Changelog |
|---|---|---|
| `feat` | A new capability | Added or Changed |
| `fix` | A bug fix | Fixed |
| `fix` for security | A vulnerability fix or hardening | Security, with what to do before updating |
| `docs` | README and `docs/` only | No |
| `ci` | Workflows | No |
| `build` | Dockerfiles, compose files, `packaging/` | Only when users notice |
| `refactor` | Code reworked without a change in behaviour | Refactored |
| `test`, `perf` | Tests; speed without a change in behaviour | No, unless users notice |
| `chore(deps)` | Dependency updates, also from Dependabot | Only when users notice |

Everything goes to `dev` first. A push to `dev` publishes the `latest-dev` and
`dev-<commit>` images. `main` is protected and takes only these pull requests:

- **A release:** `release/vX.Y.Z` named `release: vX.Y.Z`, opened by the release
  workflow. Application changes reach `main` only this way.
- **A fix to what users read or run from `main`, or to the build:** type `docs`,
  `fix`, `build` or `ci`, changing only documentation, compose files, `scripts/`,
  `packaging/`, workflows or the Dockerfile. Merge `main` into `dev` afterwards.

Pull requests into `main` need the Python, Web UI, Images, CodeQL, zizmor and PR
rules checks, and are merged with a merge commit.

A changelog entry tells users what changed and what to do. Add it under
`## [Unreleased]` in [CHANGELOG.md](CHANGELOG.md) in the pull request that makes the
change. The sections follow [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
plus Refactored. Use only those you need, each once, in this order: Added, Changed,
Deprecated, Removed, Fixed, Security, Refactored. `python scripts/release.py check`
checks them and runs in CI.

## Development and checks

Install [uv](https://docs.astral.sh/uv/) and Node.js, then run before opening a pull
request:

```sh
uv sync
uv run pytest
node --test tests/web/*.mjs
uv run ruff check .
uv run ruff format --check .
uv run basedpyright
npx --yes oxlint@1.99.0 --deny-warnings src/aidovox/web/static tests/web
uv run python scripts/privacy_scan.py
uv run python scripts/release.py check
```

Build both images with `docker compose -f compose.yaml -f compose.build.yaml build`.
When workflows change, run `actionlint` and `zizmor .github/workflows`.
[deslop-please](https://github.com/deterministic-machines/deslop-please) finds
structural problems; resolve them at their source.

- `basedpyright` reports only new type errors. The known ones are in
  `.basedpyright/baseline.json`; when a change fixes some, it updates the file, and the
  update belongs in the same commit. Do not add new errors to it.
- At least 80% of the Python lines a pull request changes must run in tests, unless it
  changes fewer than 10. To check:
  `uv run pytest --cov=aidovox --cov-report=xml`, then
  `uv run diff-cover coverage.xml --compare-branch=origin/dev --fail-under=80 --minimum-change=10`.
- `tests/telephony/test_call_order.py` plays pauses, takeovers, replies and hang-ups in
  random order. When you add something that can happen during a call, add it there.

Use only synthetic test data: phone numbers from the `+1 202 555 01xx` range, names
such as "Example Retailer", hosts under `example.invalid`. Tests never place real
calls or call paid APIs; voice and telephony providers are replaced with fakes.
Keep local settings, databases, recordings and tokens in the ignored `.local/`
directory.

## Review questions

Tests written along with a change tend to cover what its author had in mind. Before
asking for a review, go through what they may have missed:

1. **A late or second answer.** What if a reply comes after the user went to another
   screen, signed out or asked again? What if two requests run at once?
2. **A failure halfway.** What is already saved, what does the screen show, and is it
   safe to try again?
3. **The same thing elsewhere.** Is this value, rule or limit also computed in another
   place, on the server or on another screen? Do they agree?
4. **Existing records.** What happens to saved calls, scenarios and people after an
   edit, a deletion, an update or a restart?
5. **The moment in a call.** What if a pause, a takeover, an interruption or the end of
   the call comes right now, before the sound plays or while it is being prepared?
6. **Whose is it?** Can a record end up with another call, account or person?

A finding names the exact steps that lead to a wrong result. Turn it into a test.

## Releasing

1. Merge changes into `dev` with their notes under `## [Unreleased]`.
2. Run **Prepare or tag release** in GitHub Actions, select `dev` and enter a
   version such as `0.0.2` without the `v` prefix. The workflow sets the version in
   `pyproject.toml` and `uv.lock`, dates the changelog entry in UTC and opens
   `release/v<version>` against `main` as `release: v<version>`. It stops if `dev`
   lacks a commit from `main`.
3. Review the release pull request, wait for the checks and merge it. Codecov compares
   the coverage of the Python code with the last release and lists untested new lines;
   it does not cover the web UI. After the merge the same workflow tags the merge commit `v<version>` with `RELEASE_TOKEN`. The tag starts
   **Release**, which builds both images for amd64 and arm64, publishes `<version>`
   and `latest` to GHCR with provenance attestations, and creates the GitHub release
   from the changelog section.
4. Merge `main` back into `dev`.

If automatic tagging fails, tag the merged commit yourself:

```sh
git fetch origin main
VERSION=0.0.2
COMMIT=REPLACE_WITH_MERGED_COMMIT_SHA
git merge-base --is-ancestor "$COMMIT" origin/main &&
  git tag -a "v$VERSION" "$COMMIT" -m "AidoVox $VERSION" &&
  git push origin "refs/tags/v$VERSION"
```

`RELEASE_TOKEN` is a GitHub Actions secret: a fine-grained personal access token
scoped to `itwormz/aidovox` with **Contents** and **Pull requests** set to **Read and
write**. A tag pushed with the workflow's own token would not start the release.

## License and conduct

By contributing you agree that your contribution is licensed under the
[Apache License 2.0](LICENSE). Be respectful and assume good intent.
