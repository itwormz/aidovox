#!/usr/bin/env bash
# macOS Apple Silicon launcher (no daemon, no autostart, no global Python changes).
# Prepares the macos-mlx-hybrid deployment profile. Not executed during M10 preparation.
set -euo pipefail

cd "$(dirname "$0")/../.."

export AIDOVOX_DEPLOYMENT_PROFILE="${AIDOVOX_DEPLOYMENT_PROFILE:-macos-mlx-hybrid}"
export AIDOVOX_WEB_BIND="${AIDOVOX_WEB_BIND:-127.0.0.1}"
export AIDOVOX_DATA_DIR="${AIDOVOX_DATA_DIR:-$PWD/.local/instance}"

if ! command -v uv >/dev/null 2>&1; then
  echo "uv is required: https://docs.astral.sh/uv/" >&2
  exit 1
fi

exec uv run python -m aidovox serve "$@"
