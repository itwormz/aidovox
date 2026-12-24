#!/usr/bin/env bash
# Install/run AidoVox from this checkout. CPU and WSL2 use Compose; macOS uses a local launcher.
# To run the published images without a checkout, use compose.yaml alone (see README).
set -euo pipefail

cd "$(dirname "$0")/.."
MODE="${1:-cpu}"

case "$MODE" in
  cpu|wsl2)
    docker compose -f compose.yaml -f compose.build.yaml up -d --build
    echo "AidoVox started on http://127.0.0.1:${AIDOVOX_HOST_PORT:-8000}"
    ;;
  macos)
    exec packaging/macos/run.sh
    ;;
  *)
    echo "usage: packaging/install.sh [cpu|macos|wsl2]" >&2
    exit 2
    ;;
esac
