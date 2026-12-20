#!/usr/bin/env bash
# Stop and optionally remove runtime, models and user data separately.
set -euo pipefail

cd "$(dirname "$0")/.."

PURGE_DATA=false
PURGE_MODELS=false
PURGE_RUNTIME=false

for arg in "$@"; do
  case "$arg" in
    --data) PURGE_DATA=true ;;
    --models) PURGE_MODELS=true ;;
    --runtime) PURGE_RUNTIME=true ;;
    *) echo "unknown option: $arg" >&2; exit 2 ;;
  esac
done

if [ "$PURGE_DATA" = true ]; then
  docker compose down -v 2>/dev/null || true
  rm -rf ./.local/instance
  echo "removed application data (named volume and ./.local/instance)"
else
  docker compose down 2>/dev/null || true
fi

if [ "$PURGE_MODELS" = true ]; then
  rm -rf ./.local/models
  echo "removed model caches: ./.local/models"
fi
if [ "$PURGE_RUNTIME" = true ]; then
  image="$(docker compose config --images 2>/dev/null | head -n 1 || true)"
  if [ -n "$image" ]; then
    docker image rm "$image" 2>/dev/null || true
    echo "removed runtime image: $image"
  fi
fi

echo "uninstall complete (data=$PURGE_DATA models=$PURGE_MODELS runtime=$PURGE_RUNTIME)"
